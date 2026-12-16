"""A small HTTP server that imitates the Ollama endpoints used by the services.

Its vectors depend only on the words of each text, so results are always the same.
"""

import json
import zlib
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

DIMENSIONS = 64

type Message = dict[str, str]


def embed(text: str) -> list[float]:
    vector = [0.0] * DIMENSIONS
    for word in text.lower().split():
        vector[zlib.crc32(word.encode()) % DIMENSIONS] += 1.0
    return vector


class FakeOllama:
    def __init__(self, model: str) -> None:
        self.model = model
        self.reset()

        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.reply({"models": [{"model": f"{fake.model}:latest"}]})

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if fake.failures > 0:
                    fake.failures -= 1
                    self.close_connection = True
                    return
                if self.path == "/api/chat":
                    fake.chats.append(body["messages"])
                    fake.chat_options.append(body["options"])
                    message = {"role": "assistant", "content": fake.answer(body["messages"])}
                    self.reply(
                        {
                            "model": fake.model,
                            "created_at": "2026-01-01T00:00:00Z",
                            "message": message,
                            "done": True,
                            "done_reason": "stop",
                        }
                    )
                    return
                texts = body["input"] if isinstance(body["input"], list) else [body["input"]]
                self.reply({"model": fake.model, "embeddings": [embed(text) for text in texts]})

            def reply(self, data: dict) -> None:
                content = json.dumps(data).encode() + b"\n"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *args: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        Thread(target=self._server.serve_forever, daemon=True).start()

    def reset(self) -> None:
        self.failures = 0  # Number of requests to drop without a response
        self.chats: list[list[Message]] = []  # Messages of every chat request received
        self.chat_options: list[dict] = []
        self.answer: Callable[[list[Message]], str] = lambda messages: "Imitated answer"

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
