import json

import httpx
import pytest

from fotohub import AsyncFotoHub, FotoHub

SSE = (
    'data: {"id":"c1","object":"chat.completion.chunk","choices":[{"delta":{"content":"Hi"}}]}\n\n'
    'data: {"id":"c1","object":"chat.completion.chunk","choices":[{"delta":{"content":"!"}}]}\n\n'
    'data: {"id":"c1","object":"chat.completion.chunk","choices":[],"usage":{"total_tokens":5}}\n\n'
    "data: [DONE]\n\n"
)


def _client(handler):
    c = FotoHub(api_key="fh_test_x", max_retries=1)
    c._client = httpx.Client(
        base_url=c.base_url, headers=c._headers(), transport=httpx.MockTransport(handler)
    )
    return c


def test_chat_stream_yields_chunks_and_sends_stream_flag():
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=SSE)

    with _client(handler).chat(
        [{"role": "user", "content": "x"}], stream=True
    ) as stream:
        text = stream.collect()
    assert text == "Hi!"
    assert seen["stream"] is True
    assert seen["model"] == "gpt-5.6-luna"


def test_chat_tools_in_payload_and_tool_calls_returned():
    seen = {}
    body = {"choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [{"id": "t"}]}}]}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, json=body)

    tools = [{"type": "function", "function": {"name": "f", "parameters": {}}}]
    out = _client(handler).chat([{"role": "user", "content": "x"}], tools=tools, tool_choice="auto")
    assert seen["tools"] == tools and seen["tool_choice"] == "auto" and seen["stream"] is False
    assert out["choices"][0]["finish_reason"] == "tool_calls"


def test_chat_stream_error_raises_sdk_error():
    def handler(req):
        return httpx.Response(400, json={"error": {"code": "model_not_available", "message": "gone"}})

    with pytest.raises(Exception) as ei:
        _client(handler).chat([{"role": "user", "content": "x"}], model="claude-x", stream=True)
    assert "gone" in str(ei.value) or "model_not_available" in str(ei.value)


@pytest.mark.asyncio
async def test_async_chat_stream():
    def handler(req):
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=SSE)

    c = AsyncFotoHub(api_key="fh_test_x", max_retries=1)
    c._client = httpx.AsyncClient(
        base_url=c.base_url, headers=c._headers(), transport=httpx.MockTransport(handler)
    )
    stream = await c.chat([{"role": "user", "content": "x"}], stream=True)
    parts = [ch.delta_content async for ch in stream if ch.delta_content]
    assert "".join(parts) == "Hi!"
