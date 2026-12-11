from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from creator_os.errors import LLMError
from creator_os.llm import LLM, extract_json


def test_extract_json_handles_fences_and_prose():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go: {"a": {"b": 2}} hope it helps') == {"a": {"b": 2}}
    with pytest.raises(LLMError):
        extract_json("no object")
    with pytest.raises(LLMError):
        extract_json('{"a": ')


class _ChatHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        self.server.last_request = {"body": body, "auth": self.headers.get("Authorization")}
        if self.server.status != 200:
            payload = b'{"error": "boom"}'
            self.send_response(self.server.status)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        content = self.server.content
        payload = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


@pytest.fixture
def chat_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ChatHandler)
    server.status = 200
    server.content = '{"angle": "test"}'
    server.last_request = None
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    server.url = f"http://{host}:{port}"
    yield server
    server.shutdown()
    server.server_close()


def test_complete_sends_model_and_returns_text(chat_server):
    llm = LLM(chat_server.url, "key", "test-model", temperature=0.2, max_tokens=100)
    assert llm.complete("system", "user") == '{"angle": "test"}'
    request = chat_server.last_request
    assert request["auth"] == "Bearer key"
    assert request["body"]["model"] == "test-model"
    assert request["body"]["messages"][0] == {"role": "system", "content": "system"}


def test_complete_json_parses_fenced_output(chat_server):
    chat_server.content = '```json\n{"angle": "fenced"}\n```'
    llm = LLM(chat_server.url, "key", "test-model")
    assert llm.complete_json("s", "u") == {"angle": "fenced"}


def test_http_error_becomes_llm_error(chat_server):
    chat_server.status = 500
    with pytest.raises(LLMError) as exc:
        LLM(chat_server.url, "key", "m").complete("s", "u")
    assert "500" in str(exc.value)
