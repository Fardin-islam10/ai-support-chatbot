"""The AI services the chatbot can use: Groq (free plan) or Claude (paid).

Both return the same thing, so the rest of the app doesn't care which is used.
"""
import logging
import os
import time
from typing import Literal

import anthropic
import httpx
from pydantic import BaseModel, ValidationError

log = logging.getLogger("chatbot")


class ModelAnswer(BaseModel):
    kind: Literal["answer", "greeting", "handoff"]
    reply: str
    source_ids: list[str]


class AIError(Exception):
    """The AI service gave no usable answer."""


Result = tuple[ModelAnswer | None, int, int]  # answer, tokens in, tokens out


class GroqAI:
    URL = "https://api.groq.com/openai/v1/chat/completions"
    SCHEMA = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["answer", "greeting", "handoff"]},
            "reply": {"type": "string"},
            "source_ids": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["kind", "reply", "source_ids"],
        "additionalProperties": False,
    }

    def __init__(self, key: str, model: str = "openai/gpt-oss-120b", http: httpx.Client | None = None, max_wait: float = 8):
        self.model = model
        self.max_wait = max_wait  # longest pause, in seconds, when the free limit is reached
        self._http = http or httpx.Client(timeout=30)
        self._headers = {"Authorization": f"Bearer {key}"}

    def ask(self, system: str, messages: list[dict]) -> Result:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "max_completion_tokens": 1024,
            "reasoning_effort": "low",
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "chat_reply", "strict": True, "schema": self.SCHEMA},
            },
        }
        response = self._post(body)
        if response.status_code == 429:
            wait = self._seconds(response)
            if wait > self.max_wait:
                raise AIError(f"free limit reached, resets in {wait:.0f} seconds")
            time.sleep(wait)
            response = self._post(body)
        if response.status_code != 200:
            raise AIError(f"Groq returned status {response.status_code}: {response.text[:300]}")
        try:
            data = response.json()
            choice, usage = data["choices"][0], data["usage"]
            tokens = usage["prompt_tokens"], usage["completion_tokens"]
            if choice["finish_reason"] != "stop" or not choice["message"].get("content"):
                return None, *tokens
            return ModelAnswer.model_validate_json(choice["message"]["content"]), *tokens
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise AIError("reply was not in the expected format") from error

    def _post(self, body: dict) -> httpx.Response:
        try:
            return self._http.post(self.URL, json=body, headers=self._headers)
        except httpx.HTTPError as error:
            raise AIError(f"could not reach Groq ({type(error).__name__})") from error

    @staticmethod
    def _seconds(response: httpx.Response) -> float:
        try:
            return max(float(response.headers["retry-after"]), 0) + 0.5
        except (KeyError, ValueError):
            return 5


class ClaudeAI:
    def __init__(self, client: anthropic.Anthropic, model: str = "claude-opus-5-6"):
        self.client = client
        self.model = model

    def ask(self, system: str, messages: list[dict]) -> Result:
        # If a safety filter declines a request, another model answers it. Haiku does not support this.
        fallback = {} if "haiku" in self.model else {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            response = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=4000,
                system=system,
                messages=messages,
                output_format=ModelAnswer,
                output_config={"effort": "low"},
                **fallback,
            )
        except anthropic.RateLimitError as error:
            raise AIError("Claude rate limit reached") from error
        except anthropic.APIStatusError as error:
            raise AIError(f"Claude returned status {error.status_code}: {error.message}") from error
        except anthropic.APIConnectionError as error:
            raise AIError("could not reach Claude") from error
        except (ValidationError, ValueError) as error:
            raise AIError("reply was not in the expected format") from error
        answer = response.parsed_output if response.stop_reason == "end_turn" else None
        return answer, response.usage.input_tokens, response.usage.output_tokens


def ai_from_settings(max_wait: float = 8) -> GroqAI | ClaudeAI | None:
    """Groq if its key is set, else Claude, else None (the bot then quotes the documents)."""
    if key := os.getenv("GROQ_API_KEY", "").strip():
        return GroqAI(key, os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b", max_wait=max_wait)
    if key := os.getenv("ANTHROPIC_API_KEY", "").strip():
        return ClaudeAI(anthropic.Anthropic(api_key=key, timeout=30.0, max_retries=1),
                        os.getenv("CLAUDE_MODEL") or "claude-opus-5-6")
    return None
