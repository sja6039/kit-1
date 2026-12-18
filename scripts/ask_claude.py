"""Ask Kit a typed question, through the same Claude code and budget as /ask.

For trying Claude before speech recognition exists (M1-02). Each question costs about
$0.01 to $0.03 and counts toward the monthly budget. Run from server/:

    uv run --env-file ../.env python ../scripts/ask_claude.py "What's Ohm's law?"
"""

import asyncio
import os
import sys

import anthropic

from kit_server.answers import Answered
from kit_server.api.ask import Question
from kit_server.assistant.budget import BudgetLedger
from kit_server.assistant.claude import ClaudeAssistant, ClaudeConfig
from kit_server.main import CLAUDE_MAX_RETRIES, CLAUDE_TIMEOUT
from kit_server.settings import Settings
from kit_server.tools.kit import make_kit_toolbox


async def main(question: str) -> int:
    settings = Settings.from_env(os.environ)
    ledger = BudgetLedger(settings.data_dir / "budget.json", settings.monthly_budget_usd)
    assistant = ClaudeAssistant(
        anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            timeout=CLAUDE_TIMEOUT,
            max_retries=CLAUDE_MAX_RETRIES,
        ),
        ClaudeConfig(
            model=settings.claude_model,
            effort=settings.claude_effort,
            timezone=settings.timezone,
        ),
        ledger,
        make_kit_toolbox(),
    )
    result = await assistant.ask(
        Question(transcript=question, session_id="script", image=None, image_kind=None, timers=[])
    )
    if isinstance(result, Answered):
        print(result.text)
        for action in result.actions:
            print(f"  action: {action.model_dump_json()}")
        for source in result.sources:
            print(f"  source: {source.title} <{source.url}>")
        print(f"\n(cost ${result.cost_usd:.4f})")
    else:
        print(f"Not answered: {result.reason}: {result.message}")
    spent = await ledger.spent_usd()
    print(f"(this month ${spent:.4f} of ${ledger.cap_usd:.2f})")
    return 0 if isinstance(result, Answered) else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python ../scripts/ask_claude.py "your question"')
    sys.exit(asyncio.run(main(sys.argv[1])))
