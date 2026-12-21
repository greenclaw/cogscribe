"""The only neighbour of an agent's container: the proxy of bench/value to api.anthropic.com, and a name server that answers
nothing and logs each name asked for, so that direct connection attempts are seen too. With STUB=1 it also plays the API."""
import os
import socket
import threading
from http.server import ThreadingHTTPServer

import proxy


def line(*words, **_):
    os.write(1, (" ".join(words) + "\n").encode())  # one write per line: the handlers run in threads


proxy.print = line


class Server(ThreadingHTTPServer):
    def handle_error(self, *_):
        pass  # a client that hangs up early is no news


def names():
    # nosemgrep: python.lang.security.audit.network.bind.avoid-bind-to-all-interfaces
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)  # reachable from the pass's internal network only
    s.bind(("0.0.0.0", 53))
    while True:
        q, who = s.recvfrom(1500)
        labels, i = [], 12
        while i < len(q) and q[i]:
            labels.append(q[i + 1:i + 1 + q[i]].decode(errors="replace"))
            i += q[i] + 1
        line("DNS", ".".join(labels))
        s.sendto(q[:2] + b"\x81\x83" + q[4:6] + b"\0\0\0\0\0\0" + q[12:i + 5], who)  # "no such name"


if __name__ == "__main__":
    threading.Thread(target=names, daemon=True).start()
    if os.environ.get("STUB"):
        import stub
        threading.Thread(target=stub.serve, daemon=True).start()
    Server(("0.0.0.0", 3128), proxy.Handler).serve_forever()
