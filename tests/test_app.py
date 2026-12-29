import json
import time
from types import SimpleNamespace
from uuid import uuid4

import anthropic
import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient

from app.ai import ClaudeAI, GroqAI, ModelAnswer
from app.answer import Answerer, facts_missing_from
from app.knowledge import Knowledge
from app.main import ROOT, create_app
from app.store import Store


@pytest.fixture
def knowledge():
    return Knowledge(ROOT / "docs")


class FakeAI:
    """Stands in for Claude and records what it was asked."""

    def __init__(self, answer=None, stop_reason="end_turn", error=None):
        self.answer, self.stop_reason, self.error, self.calls = answer, stop_reason, error, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **request):
        self.calls.append(request)
        if self.error:
            raise self.error
        return SimpleNamespace(stop_reason=self.stop_reason, parsed_output=self.answer,
                               usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def ask_ai(knowledge, message, **fake):
    ai = FakeAI(**fake)
    return Answerer(knowledge, ClaudeAI(ai)).reply(message, []), ai


def answer(kind, reply, *ids):
    return ModelAnswer(kind=kind, reply=reply, source_ids=list(ids))


def test_ai_answer_keeps_its_source(knowledge):
    good = answer("answer", "A visit costs $79.", "prices--price-of-a-visit")
    reply, ai = ask_ai(knowledge, "How much is a visit?", answer=good)
    assert (reply.text, reply.handoff) == ("A visit costs $79.", False)
    assert [s.id for s in reply.sources] == ["prices--price-of-a-visit"]
    assert "A visit costs $79" in ai.calls[0]["messages"][-1]["content"]


@pytest.mark.parametrize("bad, reason", [
    (answer("answer", "A visit costs $49.", "prices--price-of-a-visit"), "blocked_unsupported_fact"),
    (answer("handoff", "It is probably $500. I'll pass you on."), "blocked_unsupported_fact"),
    (answer("answer", "Yes, we do that.", "made-up--section"), "blocked_no_source"),
])
def test_invented_facts_never_reach_the_customer(knowledge, bad, reason):
    reply, _ = ask_ai(knowledge, "How much is a visit?", answer=bad)
    assert reply.handoff and reply.reason == reason and bad.reply not in reply.text


def test_special_hyphens_do_not_hide_a_wrong_phone_number(knowledge):
    source = "emergencies--emergency-line"
    wrong, _ = ask_ai(knowledge, "emergency", answer=answer("answer", "Call 555\u20110777.", source))
    right, _ = ask_ai(knowledge, "emergency", answer=answer("answer", "Call 555\u20110199.", source))
    assert wrong.reason == "blocked_unsupported_fact" and right.text == "Call 555-0199."


def test_number_formats_are_compared_fairly(knowledge):
    prices = [s for s in knowledge.sections if s.document == "Prices"]
    assert facts_missing_from("From $2900 or $1,450.00, with a 25 % deposit", prices) == []
    assert facts_missing_from("Only $290", prices) == ["$290"]


request = httpx2.Request("POST", "https://example.test")


@pytest.mark.parametrize("error", [
    anthropic.APIConnectionError(request=request),
    anthropic.RateLimitError("slow down", response=httpx2.Response(429, request=request), body=None),
    anthropic.InternalServerError("broken", response=httpx2.Response(500, request=request), body=None),
    ValueError("not JSON"),
])
def test_ai_failure_still_gets_a_reply(knowledge, error):
    reply, _ = ask_ai(knowledge, "How much is a visit?", error=error)
    assert reply.handoff and "555-0142" in reply.text


def test_request_through_the_real_sdk(knowledge):
    """Uses the real Claude SDK with a pretend server, to catch wrong request fields."""
    sent = {}

    def server(request):
        sent.update(json.loads(request.content), beta=request.headers["anthropic-beta"])
        text = json.dumps({"kind": "answer", "reply": "A visit costs $79.", "source_ids": ["prices--price-of-a-visit"]})
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": "end_turn",
            "stop_sequence": None, "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 9, "output_tokens": 4}})

    client = anthropic.Anthropic(api_key="test", http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(server)))
    reply = Answerer(knowledge, ClaudeAI(client)).reply("How much is a visit?", [])
    assert reply.text == "A visit costs $79." and not reply.handoff and reply.tokens_in == 9
    assert sent["output_config"]["effort"] == "low" and sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in sent["beta"]


def test_question_in_another_language_gets_all_sections(knowledge):
    ai = FakeAI(answer("greeting", "ok"))
    bot = Answerer(knowledge, ClaudeAI(ai))
    bot.reply("\u00bfCu\u00e1nto cuesta una visita?", [])
    bot.reply("How much is a visit?", [])
    bot.reply("thanks!", [])
    assert [c["messages"][-1]["content"].count("<section id=") for c in ai.calls] == [len(knowledge.sections), 8, 0]


def groq_reply(finish="stop", **changes):
    content = json.dumps({"kind": "answer", "reply": "A visit costs $79.", "source_ids": ["prices--price-of-a-visit"], **changes})
    return httpx.Response(200, json={"choices": [{"finish_reason": finish, "message": {"content": content}}],
                                     "usage": {"prompt_tokens": 9, "completion_tokens": 4}})


def ask_groq(knowledge, *responses):
    sent, queue = [], list(responses)

    def server(request):
        sent.append(request)
        step = queue.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    ai = GroqAI("test-key", http=httpx.Client(transport=httpx.MockTransport(server)))
    return Answerer(knowledge, ai).reply("How much is a visit?", []), sent


def test_groq_answers_with_a_source(knowledge):
    reply, sent = ask_groq(knowledge, groq_reply())
    assert reply.text == "A visit costs $79." and [s.id for s in reply.sources] == ["prices--price-of-a-visit"]
    body = json.loads(sent[0].content)
    assert sent[0].headers["authorization"] == "Bearer test-key" and body["model"] == "openai/gpt-oss-120b"
    assert body["response_format"]["json_schema"]["strict"] is True


def test_groq_short_limit_is_waited_out(knowledge):
    reply, sent = ask_groq(knowledge, httpx.Response(429, headers={"retry-after": "0"}), groq_reply())
    assert reply.text == "A visit costs $79." and len(sent) == 2


@pytest.mark.parametrize("response", [
    httpx.Response(429, headers={"retry-after": "3600"}), httpx.Response(401), httpx.Response(200, text="oops"),
    httpx.ConnectError("offline"), groq_reply(kind="other"), groq_reply(finish="length"), groq_reply(reply="Only $5!"),
])
def test_groq_problems_hand_over(knowledge, response):
    reply, sent = ask_groq(knowledge, response)
    assert reply.handoff and "$5" not in reply.text and len(sent) == 1


def test_ai_is_given_the_right_section_for_every_question(knowledge):
    cases = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    for case in (c for c in cases if "source" in c):
        assert case["source"] in [s.id for s, _, _ in knowledge.search(case["ask"], 8)], case["ask"]


def test_ai_refusal_hands_over(knowledge):
    reply, _ = ask_ai(knowledge, "How much is a visit?", stop_reason="refusal")
    assert reply.handoff and reply.text


def test_gas_smell_never_waits_for_the_ai(knowledge):
    reply, ai = ask_ai(knowledge, "there is a gas smell in the basement")
    assert "911" in reply.text and ai.calls == []


def test_haiku_is_called_without_the_fallback_option(knowledge):
    ai = FakeAI(answer("greeting", "Hi!"))
    Answerer(knowledge, ClaudeAI(ai, "claude-haiku-5-5")).reply("hi", [])
    assert "fallbacks" not in ai.calls[0]


def test_follow_up_question_keeps_the_topic(knowledge):
    ai = FakeAI(answer("greeting", "ok"))
    history = [{"role": "user", "content": "How do I cancel a visit?"}, {"role": "assistant", "content": "..."}]
    Answerer(knowledge, ClaudeAI(ai)).reply("and for a tankless one?", history)
    assert "cancel-or-change" in ai.calls[0]["messages"][-1]["content"]


def test_edited_document_is_used_without_restart(tmp_path):
    page = tmp_path / "prices.md"
    page.write_text("# Prices\n\n## Visit\nA visit costs $10.", encoding="utf-8")
    bot = Answerer(Knowledge(tmp_path))
    assert "$10" in bot.reply("visit price", []).text
    page.write_text("# Prices\n\n## Visit\nA visit now costs $250.", encoding="utf-8")
    assert "$250" in bot.reply("visit price", []).text


class Webhook:
    def __init__(self, *statuses):
        self.statuses, self.received = list(statuses), []

    def __call__(self, request):
        self.received.append(request)
        return httpx.Response(self.statuses.pop(0) if self.statuses else 200)


@pytest.fixture
def site(tmp_path, knowledge):
    def start(webhook=None):
        store = Store(tmp_path / "test.db")
        http = httpx.AsyncClient(transport=httpx.MockTransport(webhook)) if webhook else None
        app = create_app(Answerer(knowledge), store, "https://n8n.test/hook" if webhook else "", http)
        return TestClient(app), store
    return start


def enquiry(**changes):
    return {"enquiry_id": str(uuid4()), "session_id": str(uuid4()), "name": "Test",
            "contact": "a@example.com", "details": "Leak", **changes}


def wait_for(check):
    end = time.monotonic() + 3
    while not check():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.02)


def test_chat_replies_and_saves_the_conversation(site):
    client, store = site()
    session = str(uuid4())
    with client:
        data = client.post("/api/chat", json={"session_id": session, "message": "How much is a visit?"}).json()
        assert "$79" in data["reply"] and data["sources"][0]["label"] == "Prices: Price of a visit"
        assert [t["role"] for t in store.history(session)] == ["user", "assistant"]


def test_double_click_sends_one_enquiry(site):
    hook = Webhook()
    client, store = site(hook)
    body = enquiry()
    with client:
        assert client.post("/api/enquiry", json=body).status_code == 200
        assert client.post("/api/enquiry", json=body).status_code == 200
        wait_for(lambda: not store.undelivered())
        assert len(store.enquiries()) == len(hook.received) == 1


def test_enquiry_survives_n8n_being_down(site):
    hook = Webhook(500)
    client, store = site(hook)
    with client:
        assert client.post("/api/enquiry", json=enquiry()).json() == {"saved": True}
        wait_for(lambda: store.enquiries()[0]["attempts"] == 1)
        assert "500" in store.undelivered()[0]["last_error"]
        client.portal.call(client.app.state.deliver)
        assert store.undelivered() == [] and len(hook.received) == 2


@pytest.mark.parametrize("changes", [{"name": " "}, {"contact": "nope"}, {"enquiry_id": "x"}])
def test_incomplete_enquiry_is_rejected(site, changes):
    client, store = site()
    with client:
        assert client.post("/api/enquiry", json=enquiry(**changes)).status_code == 422
        assert store.enquiries() == []


def test_too_many_messages_are_stopped(site):
    client, _ = site()
    body = {"session_id": str(uuid4()), "message": "hi"}
    with client:
        codes = [client.post("/api/chat", json=body).status_code for _ in range(31)]
    assert codes == [200] * 30 + [429]


def test_private_files_are_not_served(site):
    client, _ = site()
    with client:
        for path in ("/.env", "/../.env", "/data/chatbot.db", "/%2e%2e/.env.example"):
            assert client.get(path).status_code == 404
