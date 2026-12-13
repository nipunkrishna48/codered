"""HF Space transport: ChatML formatting + Gradio queue protocol (mocked)."""

import json

import httpx
import pytest

from app.synthlm import llm

_REAL_CLIENT = httpx.Client


def _fake_client_factory(handler):
    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return _REAL_CLIENT(*args, **kwargs)
    return factory


@pytest.fixture
def hf_space(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        if request.url.path.endswith("/gradio_api/queue/join"):
            seen["join_body"] = json.loads(request.content)
            return httpx.Response(200, json={"event_id": "evt-1"})
        if request.url.path.endswith("/gradio_api/queue/data"):
            payload = {"msg": "process_completed", "success": True,
                       "output": {"data": ["grounded answer"]}}
            body = f"event: message\ndata: {json.dumps(payload)}\n\n"
            return httpx.Response(200, content=body,
                                  headers={"content-type": "text/event-stream"})
        if request.url.path.endswith("/config"):
            return httpx.Response(200, json={"components": []})
        return httpx.Response(404, json={"detail": "not found"})

    monkeypatch.setattr(llm, "TRANSPORT", "hf-space")
    monkeypatch.setattr(llm, "HF_SPACE_URL", "https://example.hf.space")
    monkeypatch.setattr(llm.httpx, "Client", _fake_client_factory(handler))
    return seen


def test_format_chatml_matches_modelfile_template():
    text = llm.format_chatml([
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
    ])
    assert text == ("<|im_start|>system\nSYS<|im_end|>\n"
                    "<|im_start|>user\nhello<|im_end|>\n"
                    "<|im_start|>assistant\nhi<|im_end|>\n"
                    "<|im_start|>assistant\n")


def test_hf_stream_chat_round_trip(hf_space):
    events = list(llm.stream_chat([{"role": "user", "content": "q?"}]))
    assert events[0] == {"type": "token", "text": "grounded answer"}
    assert events[1]["type"] == "stats"
    prompt = hf_space["join_body"]["data"][0]
    assert prompt.startswith("<|im_start|>user\nq?<|im_end|>\n<|im_start|>assistant\n")


def test_hf_health_online(hf_space):
    result = llm.health()
    assert result["online"] is True and result["model_present"] is True


def test_hf_generate_queue_full(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/gradio_api/queue/data"):
            body = 'event: message\ndata: {"msg": "queue_full"}\n\n'
            return httpx.Response(200, content=body,
                                  headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json={"event_id": "evt-1"})

    monkeypatch.setattr(llm, "TRANSPORT", "hf-space")
    monkeypatch.setattr(llm, "HF_SPACE_URL", "https://example.hf.space")
    monkeypatch.setattr(llm.httpx, "Client", _fake_client_factory(handler))
    with pytest.raises(RuntimeError, match="queue is full"):
        llm.hf_generate("prompt")
