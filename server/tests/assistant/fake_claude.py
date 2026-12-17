"""A fake Claude API: the real SDK talks to this over an in-memory HTTP transport.

The SDK builds real requests and parses real-shaped responses, so tests check what Kit
actually sends, without network access or cost (CLAUDE.md rule 3).
"""

import json
from typing import Any

import anthropic
import httpx2

Json = dict[str, Any]


def message(
    text: str | None = "Top left. That's 10 kΩ.",
    *,
    stop_reason: str = "end_turn",
    input_tokens: int = 1_000,
    output_tokens: int = 200,
    model: str = "claude-opus-5-5",
    content: list[Json] | None = None,
    usage: Json | None = None,
    stop_details: Json | None = None,
) -> Json:
    blocks: list[Json] = [{"type": "thinking", "thinking": "", "signature": "sig"}]
    if text is not None:
        blocks.append({"type": "text", "text": text})
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content if content is not None else blocks,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "stop_details": stop_details,
        "usage": usage
        or {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        },
    }


class FakeClaude:
    """Replies with queued responses in order, and records each request."""

    def __init__(self, *replies: Json | int) -> None:
        # A dict is a 200 response body; an int is an error status.
        self.replies = list(replies)
        self.requests: list[httpx2.Request] = []

    @property
    def bodies(self) -> list[Json]:
        return [json.loads(r.content) for r in self.requests]

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, int):
            error = {"type": "error", "error": {"type": "api_error", "message": "boom"}}
            return httpx2.Response(reply, json=error, headers={"request-id": "req_test"})
        return httpx2.Response(200, json=reply, headers={"request-id": "req_test"})

    def client(
        self, transport: httpx2.AsyncBaseTransport | None = None
    ) -> anthropic.AsyncAnthropic:
        return anthropic.AsyncAnthropic(
            api_key="test-key-not-real",
            max_retries=0,
            http_client=anthropic.DefaultAsyncHttpxClient(
                transport=transport or httpx2.MockTransport(self.handle)
            ),
        )
