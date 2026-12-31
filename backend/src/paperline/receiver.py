"""A small system that receives webhooks, for the demo and for tests. Not part of the product.

It shows what a receiver has to do: check the signature, and use the ID to recognise a message that
arrives a second time. `GET /` lists what arrived. `?wait=5` in the address delays the answer, so
that a test can stop the worker in the middle of a request.
"""

import json
import logging
import os
import threading
import time
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from paperline.security.signatures import is_valid

LARGEST_BODY = 1_000_000
MOST_MESSAGES = 1000
logger = logging.getLogger(__name__)


@dataclass
class Message:
    id: str
    data: object
    requests: int = 1
    answered: int = 0
    # The run that was started again. A receiver can ask a person before it acts a second time.
    rerun_of: str | None = None


class Receiver(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], secret: str) -> None:
        super().__init__(address, _Handler)
        self.secret = secret
        self.messages: dict[str, Message] = {}
        self.lock = threading.Lock()


class _Handler(BaseHTTPRequestHandler):
    server: Receiver

    def do_GET(self) -> None:
        with self.server.lock:
            messages = [asdict(message) for message in self.server.messages.values()]
        self._answer(200, {"messages": messages})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        if length > LARGEST_BODY:
            self._answer(413, {"error": "too large"})
            return
        body = self.rfile.read(length)
        message_id = self.headers.get("webhook-id", "")
        if not is_valid(
            self.server.secret,
            message_id,
            self.headers.get("webhook-timestamp", ""),
            self.headers.get("webhook-signature", ""),
            body,
        ):
            self._answer(401, {"error": "wrong signature"})
            return
        with self.server.lock:
            message = self.server.messages.get(message_id)
            if message is None:
                if len(self.server.messages) >= MOST_MESSAGES:
                    del self.server.messages[next(iter(self.server.messages))]
                content = json.loads(body)
                message = Message(message_id, content.get("data"), rerun_of=content.get("rerun_of"))
                self.server.messages[message_id] = message
            else:
                # The effect happened with the first request. This one only gets the same answer.
                message.requests += 1
            first = message.requests == 1
        wait = parse_qs(urlsplit(self.path).query).get("wait", ["0"])[0]
        if first:
            time.sleep(min(float(wait), 60))
        with self.server.lock:
            message.answered += 1
        self._answer(200, {"received": message_id, "repeated": not first})

    def _answer(self, status: int, body: object) -> None:
        content = json.dumps(body).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except OSError:
            logger.info("sender_disconnected")

    def log_message(self, *_: object) -> None:
        pass


def serve_receiver(host: str, port: int) -> None:
    secret = os.environ.get("WEBHOOK_SECRET_DEMO")
    if not secret:
        raise SystemExit("Set WEBHOOK_SECRET_DEMO first.")
    with Receiver((host, port), secret) as server:
        server.serve_forever()
