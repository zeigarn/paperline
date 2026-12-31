"""The Ollama provider against a real HTTP server that behaves well, badly, slowly or not at all."""

import json
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from paperline.ai.base import (
    AiError,
    AiInputTooLarge,
    AiNotConfigured,
    AiRequest,
    AiTimeout,
)
from paperline.ai.ollama import OllamaProvider

SCHEMA = {
    "type": "object",
    "properties": {
        "number": {"type": "string", "maxLength": 2000},
        "maxLength": {"type": "string"},
    },
}
Reply = Callable[[BaseHTTPRequestHandler], None]


class FakeOllama:
    def __init__(self) -> None:
        self.reply: Reply = lambda handler: None
        self.requests: list[tuple[str, Any]] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                fake.requests.append((self.path, json.loads(body)))
                fake.reply(self)

            def do_GET(self) -> None:
                fake.requests.append((self.path, None))
                fake.reply(self)

            def log_message(self, *_: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.block_on_close = False
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def provider(self) -> OllamaProvider:
        return OllamaProvider(self.url, "qwen3:8b", 16_384)


@pytest.fixture
def ollama() -> Iterator[FakeOllama]:
    fake = FakeOllama()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


def send(handler: BaseHTTPRequestHandler, *lines: Any, status: int = 200, pause: float = 0) -> None:
    handler.send_response(status)
    handler.end_headers()
    for line in lines:
        text = line if isinstance(line, str) else json.dumps(line)
        try:
            handler.wfile.write(text.encode() + b"\n")
        except OSError:  # the provider has given up, as it should
            return
        time.sleep(pause)


def piece(content: str, **more: Any) -> dict[str, Any]:
    return {"message": {"role": "assistant", "content": content}, "done": False} | more


def ask(provider: OllamaProvider, seconds: float = 5) -> Any:
    return provider.generate(AiRequest("system", "prompt", SCHEMA, seconds, "source"))


def test_the_pieces_of_the_answer_are_put_together(ollama: FakeOllama) -> None:
    end = piece("", done=True, done_reason="stop", prompt_eval_count=900, eval_count=12)
    ollama.reply = lambda handler: send(handler, piece('{"number"'), piece(': "A-1"}'), end)
    response = ask(ollama.provider())
    assert (response.text, response.input_tokens, response.output_tokens) == (
        '{"number": "A-1"}', 900, 12,
    )  # fmt: skip

    path, body = ollama.requests[0]
    assert path == "/api/chat"
    assert [message["role"] for message in body["messages"]] == ["system", "user"]
    # Without these, Ollama would shorten a long document and answer as if nothing had happened.
    assert (body["truncate"], body["shift"]) == (False, False)
    assert body["options"]["num_ctx"] == 16_384
    assert (body["options"]["temperature"], body["think"]) == (0, False)
    # Length limits make the grammar huge. The field with the same name must stay.
    assert body["format"]["properties"] == {
        "number": {"type": "string"},
        "maxLength": {"type": "string"},
    }


@pytest.mark.parametrize(
    ("status", "message", "error", "part"),
    [
        (404, "model 'qwen3:8b' not found", AiNotConfigured, "ollama pull qwen3:8b"),
        (400, "the input length exceeds the context length", AiInputTooLarge, "not shortened"),
        (413, "the input length exceeds the context length", AiInputTooLarge, "not shortened"),
        (400, "invalid format", AiNotConfigured, "invalid format"),
        (500, "out of memory", AiError, "out of memory"),
        (503, "server busy", AiError, "server busy"),
        (302, "", AiError, "status 302"),
    ],
)
def test_refusals_are_explained(
    ollama: FakeOllama, status: int, message: str, error: type[AiError], part: str
) -> None:
    body = {"error": message} if message else "moved"
    ollama.reply = lambda handler: send(handler, body, status=status)
    with pytest.raises(error, match=part) as caught:
        ask(ollama.provider())
    assert caught.type is error


@pytest.mark.parametrize(
    ("lines", "error", "part"),
    [
        ([piece("{"), {"error": "the runner crashed"}], AiError, "the runner crashed"),
        ([piece("{")], AiError, "in the middle"),
        ([], AiError, "in the middle"),
        (["<html>"], AiError, "not an answer"),
        (["[]"], AiError, "not an answer"),
        ([{"done": True}], AiError, "not an answer"),
        ([piece("{", done=True, done_reason="length")], AiInputTooLarge, "cut off"),
    ],
)
def test_a_broken_answer_is_never_used(
    ollama: FakeOllama, lines: list[Any], error: type[AiError], part: str
) -> None:
    ollama.reply = lambda handler: send(handler, *lines)
    with pytest.raises(error, match=part) as caught:
        ask(ollama.provider())
    assert caught.type is error


def test_a_model_that_never_ends_is_stopped_at_the_deadline(ollama: FakeOllama) -> None:
    # Every piece arrives quickly, so a limit for the time between two pieces is not enough.
    ollama.reply = lambda handler: send(handler, *[piece("x")] * 200, pause=0.02)
    started = time.monotonic()
    with pytest.raises(AiTimeout):
        ask(ollama.provider(), seconds=0.3)
    assert time.monotonic() - started < 2


def test_a_server_that_says_nothing_is_a_timeout(ollama: FakeOllama) -> None:
    ollama.reply = lambda handler: time.sleep(1)
    with pytest.raises(AiTimeout):
        ask(ollama.provider(), seconds=0.2)


def test_a_server_that_does_not_run_can_be_tried_again(ollama: FakeOllama) -> None:
    ollama.server.shutdown()
    ollama.server.server_close()
    with pytest.raises(AiError, match="cannot be reached") as caught:
        ask(ollama.provider())
    assert caught.value.retryable


def test_documents_are_not_sent_to_a_proxy(
    ollama: FakeOllama, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("ALL_PROXY", "http://127.0.0.1:1")
    ollama.reply = lambda handler: send(handler, piece("{}", done=True, done_reason="stop"))
    assert ask(ollama.provider()).text == "{}"


@pytest.mark.parametrize(
    ("models", "available", "part"),
    [
        ([{"name": "qwen3:8b"}], True, "ready"),
        ([{"name": "qwen3:8b:latest"}], True, "ready"),
        ([{"name": "llama3.2:3b"}], False, "ollama pull"),
        ([{"other": 1}], False, "cannot be reached"),
    ],
)
def test_the_status_says_what_to_do(
    ollama: FakeOllama, models: list[Any], available: bool, part: str
) -> None:
    ollama.reply = lambda handler: send(handler, {"models": models})
    status = ollama.provider().status()
    assert status.available is available
    assert part in status.detail


def test_a_password_in_the_address_is_not_shown() -> None:
    status = OllamaProvider("http://person:secret@127.0.0.1:1", "qwen3:8b", 16_384).status()
    assert "127.0.0.1:1" in status.detail
    assert "secret" not in status.detail
