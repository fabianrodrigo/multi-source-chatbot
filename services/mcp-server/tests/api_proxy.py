"""Stands between the MCP Server and the real Knowledge API, to observe writes and cause errors."""

import http.client
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit


class ApiProxy:
    def __init__(self, target: str) -> None:
        self.writes: list[str] = []  # Such as "PUT /graph/relationships"
        self.fails: Callable[[str], bool] = lambda request: False
        self.replies: dict[str, bytes] = {}  # Fixed replies by method
        proxy = self
        address = urlsplit(target).netloc

        class Handler(BaseHTTPRequestHandler):
            def _forward(self) -> None:
                request = f"{self.command} {self.path}"
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.command != "GET":
                    proxy.writes.append(request)
                if proxy.fails(request):
                    status, content = 503, b"{}"
                elif self.command in proxy.replies:
                    status, content = 200, proxy.replies[self.command]
                else:
                    connection = http.client.HTTPConnection(address, timeout=30)
                    headers = {"Content-Type": "application/json"}
                    connection.request(self.command, self.path, body, headers)
                    response = connection.getresponse()
                    status, content = response.status, response.read()
                    connection.close()
                self.send_response(status)
                if status != 204:
                    self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            do_GET = do_PUT = do_DELETE = _forward

            def log_message(self, *_: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        Thread(target=self._server.serve_forever, daemon=True).start()

    def reset(self) -> None:
        self.writes.clear()
        self.replies.clear()
        self.fails = lambda request: False

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
