"""Fake FreeModel Chat Completions transport for M3 tests (no network, no real key)."""
import json

import httpx


def wrap(obj):
    """A FreeModel-shaped response body holding `obj` as submit_itinerary arguments."""
    return {"choices": [{"finish_reason": "tool_calls", "message": {
        "content": None,
        "tool_calls": [{"type": "function", "function": {
            "name": "submit_itinerary", "arguments": json.dumps(obj),
        }}],
    }}]}


class FakeClient(httpx.Client):
    """httpx client whose requests go to `handler`; each request is recorded in `calls`."""

    def __init__(self, handler):
        self.calls = []

        def record(request):
            self.calls.append(request)
            return handler(request)

        super().__init__(transport=httpx.MockTransport(record))


def transport(handler):
    return FakeClient(handler)


def ok(obj):
    return transport(lambda request: httpx.Response(200, json=wrap(obj)))
