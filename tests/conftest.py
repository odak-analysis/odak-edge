import pytest


@pytest.fixture
def tiny_clip(tmp_path):
    """A synthetic 64x48, 10 FPS, 50-frame clip; every pixel of frame i has value i * 5."""
    import cv2
    import numpy as np

    path = tmp_path / "tiny.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (64, 48))
    for i in range(50):
        writer.write(np.full((48, 64, 3), i * 5, np.uint8))
    writer.release()
    return path


class AggregateServer:
    """A local HTTP server that records what it receives and answers from a queue."""

    def __init__(self):
        import http.server
        import json
        import threading
        import time

        owner = self
        self.received = []  # (headers, JSON body) of each request
        self.replies = []   # (status, body bytes, extra headers), used once each
        self.delay = 0.0

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                owner.received.append((dict(self.headers), json.loads(body)))
                if owner.delay:
                    time.sleep(owner.delay)
                status, reply, headers = (owner.replies.pop(0) if owner.replies
                                          else (200, b'{"stored": {}}', {}))
                self.send_response(status)
                self.send_header("Content-Length", str(len(reply)))
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(reply)

            def log_message(self, *args):
                pass

        class QuietServer(http.server.ThreadingHTTPServer):
            def handle_error(self, request, client_address):
                pass  # a client that gave up (timeout test) must not print into other tests

        self._server = QuietServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}/api/edge/aggregates"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def aggregate_server():
    server = AggregateServer()
    yield server
    server.close()
