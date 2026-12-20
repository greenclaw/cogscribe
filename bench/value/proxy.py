"""CONNECT proxy that reaches api.anthropic.com:443 only; logs host names, never payload."""
import select
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ALLOW = {"api.anthropic.com:443"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        allowed = self.path in ALLOW
        print("ALLOW" if allowed else "DENY", self.path, flush=True)
        if not allowed:
            self.send_error(403)
            return
        host, port = self.path.split(":")
        with socket.create_connection((host, int(port)), 30) as up:
            self.send_response(200)
            self.end_headers()
            while True:
                ready, _, _ = select.select([self.connection, up], [], [], 900)
                if not ready:
                    return
                for s in ready:
                    data = s.recv(65536)
                    if not data:
                        return
                    (up if s is self.connection else self.connection).sendall(data)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 3128), Handler).serve_forever()
