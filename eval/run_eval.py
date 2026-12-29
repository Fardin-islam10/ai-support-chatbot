"""Asks every question in questions.json and checks the replies.

    python eval/run_eval.py

A question passes when the right source is shown and the key fact is in the
reply, or, for questions the documents can't answer, when the bot hands over
to a person. With a key set, each question uses one AI call.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402

from app.ai import GroqAI, ai_from_settings  # noqa: E402
from app.answer import Answerer  # noqa: E402
from app.knowledge import Knowledge  # noqa: E402


def problems(case: dict, reply) -> list[str]:
    found = []
    if case.get("handoff"):
        if not reply.handoff:
            found.append("should have handed over to a person")
    else:
        if reply.handoff:
            found.append(f"handed over instead of answering ({reply.reason})")
        if case["source"] not in [s.id for s in reply.sources]:
            found.append(f"expected source {case['source']}, got {[s.id for s in reply.sources]}")
    found += [f"missing '{t}'" for t in case.get("contains", []) if t.lower() not in reply.text.lower()]
    found += [f"must not say '{t}'" for t in case.get("not_contains", []) if t.lower() in reply.text.lower()]
    return found


def main() -> int:
    load_dotenv(ROOT / ".env")
    bot = Answerer(Knowledge(ROOT / "docs"), ai_from_settings(max_wait=60))
    cases = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    print(f"Mode: {f'AI ({bot.ai.model})' if bot.mode == 'ai' else 'quotes only, no AI'}\n")
    if isinstance(bot.ai, GroqAI):
        print("Going slowly to stay inside the free limit. This takes about 3 minutes.\n", flush=True)
        replies = []
        for case in cases:
            replies.append(bot.reply(case["ask"], []))
            if replies[-1].tokens_in:
                time.sleep(7)
    else:
        with ThreadPoolExecutor(4) as pool:
            replies = list(pool.map(lambda c: bot.reply(c["ask"], []), cases))
    passed = 0
    for case, reply in zip(cases, replies):
        issues = problems(case, reply)
        passed += not issues
        print(f"{'PASS' if not issues else 'FAIL'}  {case['ask']}")
        if issues:
            print(f"      {'; '.join(issues)}\n      reply: {reply.text}")
    print(f"\n{passed} of {len(cases)} passed")
    if bot.mode == "ai":
        print(f"Tokens: {sum(r.tokens_in for r in replies)} in, {sum(r.tokens_out for r in replies)} out")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
