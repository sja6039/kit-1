"""What a Claude response cost, from its token usage (PRD F-7).

Prices are US dollars per million tokens, from Anthropic's pricing (checked 2026-12-16). With
refusal fallbacks on, one response can include attempts by more than one model; each is priced
at its own model's rates, as Anthropic bills it.
"""

import logging
from dataclasses import dataclass

from anthropic.types.beta import BetaCacheCreation, BetaUsage

logger = logging.getLogger(__name__)

_PER_TOKEN = 1 / 1_000_000


@dataclass(frozen=True)
class Prices:
    input: float
    output: float
    cache_write_5m: float
    cache_write_1h: float
    cache_read: float


PRICES: dict[str, Prices] = {
    "claude-opus-5-5": Prices(4.00, 20.00, 5.00, 8.00, 0.20),
    # The models refusal fallbacks can move a question to.
    "claude-opus-5": Prices(5.00, 25.00, 6.25, 10.00, 0.50),
    "claude-opus-4-8": Prices(5.00, 25.00, 6.25, 10.00, 0.50),
}

# Anthropic web search, per search, on top of tokens (checked 2026-12-17). Failed searches
# aren't billed and aren't counted in usage.
WEB_SEARCH_USD = 10.00 / 1_000

# For a model missing from the table: the highest current rates (Claude Fable 5.1), so the
# budget over-counts rather than under-counts. A warning names the model to add.
UNKNOWN_MODEL_PRICES = Prices(10.00, 50.00, 12.50, 20.00, 1.00)


def prices_for(model: str) -> Prices:
    found = PRICES.get(model)
    if found is None:
        logger.warning("no prices for model %s; counting at the highest rates", model)
        return UNKNOWN_MODEL_PRICES
    return found


def _attempt_cost(
    prices: Prices,
    *,
    input_tokens: int,
    output_tokens: int,
    cache_read: int,
    cache_write: int,
    cache_creation: BetaCacheCreation | None,
) -> float:
    if cache_creation is not None:
        write_1h = cache_creation.ephemeral_1h_input_tokens
        write_5m = cache_write - write_1h
    else:
        write_1h, write_5m = 0, cache_write
    dollars_per_million = (
        input_tokens * prices.input
        + output_tokens * prices.output
        + cache_read * prices.cache_read
        + write_5m * prices.cache_write_5m
        + write_1h * prices.cache_write_1h
    )
    return dollars_per_million * _PER_TOKEN


def cost_usd(usage: BetaUsage, requested_model: str) -> float:
    """Dollars for one API response, summed over every attempt it reports.

    Attempts declined before any output are counted too: over-counting a few input tokens
    is safer for a budget than guessing they were free.
    """
    searches = usage.server_tool_use.web_search_requests if usage.server_tool_use else 0
    return _token_cost(usage, requested_model) + searches * WEB_SEARCH_USD


def _token_cost(usage: BetaUsage, requested_model: str) -> float:
    if not usage.iterations:
        return _attempt_cost(
            prices_for(requested_model),
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read=usage.cache_read_input_tokens or 0,
            cache_write=usage.cache_creation_input_tokens or 0,
            cache_creation=usage.cache_creation,
        )
    total = 0.0
    for attempt in usage.iterations:
        model = getattr(attempt, "model", None) or requested_model
        total += _attempt_cost(
            prices_for(model),
            input_tokens=attempt.input_tokens,
            output_tokens=attempt.output_tokens,
            cache_read=attempt.cache_read_input_tokens,
            cache_write=attempt.cache_creation_input_tokens,
            cache_creation=attempt.cache_creation,
        )
    return total
