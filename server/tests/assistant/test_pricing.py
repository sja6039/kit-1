import logging

import pytest
from anthropic.types.beta import BetaUsage

from kit_server.assistant.pricing import cost_usd


def usage(**fields: object) -> BetaUsage:
    base: dict[str, object] = {"input_tokens": 0, "output_tokens": 0}
    return BetaUsage.model_validate(base | fields)


def test_input_and_output_at_opus_5_5_rates() -> None:
    cost = cost_usd(usage(input_tokens=1_000_000, output_tokens=1_000_000), "claude-opus-5-5")

    assert cost == pytest.approx(4.00 + 20.00)


def test_cache_reads_and_writes() -> None:
    cost = cost_usd(
        usage(
            cache_read_input_tokens=1_000_000,
            cache_creation_input_tokens=2_000_000,
            cache_creation={
                "ephemeral_5m_input_tokens": 1_000_000,
                "ephemeral_1h_input_tokens": 1_000_000,
            },
        ),
        "claude-opus-5-5",
    )

    assert cost == pytest.approx(0.20 + 5.00 + 8.00)


def test_each_fallback_attempt_is_priced_at_its_own_model() -> None:
    attempts = usage(
        input_tokens=1_000_000,
        iterations=[
            {
                "type": "message",
                "model": "claude-opus-5-5",
                "input_tokens": 1_000_000,
                "output_tokens": 0,
                "cache_read_input_tokens": 0,
                "cache_creation_input_tokens": 0,
            },
            {
                "type": "fallback_message",
                "model": "claude-opus-4-8",
                "input_tokens": 1_000_000,
                "output_tokens": 1_000_000,
                "cache_read_input_tokens": 0,
                "cache_creation_input_tokens": 0,
            },
        ],
    )

    assert cost_usd(attempts, "claude-opus-5-5") == pytest.approx(4.00 + 5.00 + 25.00)


def test_unknown_model_counts_high_and_warns(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        cost = cost_usd(usage(input_tokens=1_000_000), "claude-something-new")

    assert cost == pytest.approx(10.00)
    assert "claude-something-new" in caplog.text


def test_web_searches_cost_a_cent_each_on_top_of_tokens() -> None:
    searched = usage(
        input_tokens=1_000_000,
        server_tool_use={"web_search_requests": 3, "web_fetch_requests": 0},
    )

    assert cost_usd(searched, "claude-opus-5-5") == pytest.approx(4.00 + 0.03)
