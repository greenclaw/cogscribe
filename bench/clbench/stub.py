"""Plays the Messages API at api.anthropic.com, so that a pass runs end to end without a model or a credential.

It is no model: on a question it lists the tables, then answers "0"; on a verdict it writes one memory note and its index line;
for engram's curator it adds one note through a change-set and clears the queue; for claude-mem's observer it returns one
observation or summary in the form its prompt asks for. Rows of such a pass are marked as stub."""
import json
import os
import re
import ssl
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MEMORY = "/workspace/.claude/projects/-workspace/memory"
NOTE = "---\nname: stub-{n}\ndescription: The stub's note number {n} about the database\nmetadata:\n  type: project\n---\nStub note {n}.\n"
CHANGE = {"changes": [{"op": "ADD", "name": "stub-curated-{n}", "type": "project", "relation": "new",
                       "description": "SQLite database of product tables: how to explore its schema with few queries ({n})",
                       "body": "Curated stub note {n}: list the tables first."}]}


# What a subscription at its limit gets, and a plain overload.
OBSERVER = {"observer-limit": (429, "rate_limit_error", {"anthropic-ratelimit-unified-status": "rejected", "anthropic-ratelimit-unified-reset": str(int(time.time()) + 3600),
                                                         "anthropic-ratelimit-unified-representative-claim": "five_hour"}),
            "observer-overload": (529, "overloaded_error", {}), "observer-refused": (400, "invalid_request_error", {})}


def last_user(messages):
    """(tool results since the last user text, that text)."""
    done = 0
    for m in reversed(messages):
        if m["role"] != "user":
            continue
        blocks = [{"type": "text", "text": m["content"]}] if isinstance(m["content"], str) else m["content"]
        results = [b for b in blocks if b.get("type") == "tool_result"]
        if not results:
            return done, "\n".join(b.get("text", "") for b in blocks)
        done += len(results)
    return done, ""


def bash(command):
    return "Bash", {"command": command, "description": "stub"}


def answer(body):
    done, text = last_user(body.get("messages", []))
    if "<observation>" in text or "<summary>" in text or "<observation>" in json.dumps(body.get("system", "")):
        kind = "summary" if "<summary>" in text and "PROGRESS SUMMARY" in text.upper() else "observation"
        return "text", {"summary": "<summary><request>stub request</request><investigated>stub</investigated><learned>stub learned</learned>"
                                   "<completed>stub</completed><next_steps>stub</next_steps><notes>stub</notes></summary>",
                        "observation": "<observation><type>discovery</type><title>Stub observation</title><subtitle>stub</subtitle>"
                                       "<facts><fact>stub fact</fact></facts><narrative>The stub saw a tool call.</narrative>"
                                       "<concepts><concept>how-it-works</concept></concepts><files_read></files_read>"
                                       "<files_modified></files_modified></observation>"}[kind]
    clear = re.findall(r"`(engram pending clear --dir [^`]+)`", text)  # the skill shows a template first
    if clear and body.get("tools") and os.environ.get("STUB_FAIL") == "curator-talks":  # it ends well and has done nothing: engram records what it said
        return "text", "The answer is 4711, see SELECT count(*) FROM orders. I met no quota and no usage limit."
    if clear and body.get("tools"):
        n = re.sub(r"\W", "", clear[-1])[-6:].lower()
        change = json.dumps(CHANGE).replace("{n}", n)
        path = re.search(r"/tmp/engram-curate-\w+", json.dumps(body))[0] + "/changes.json"  # the curator's own directory
        steps = [("Write", {"file_path": path, "content": change}), bash(f"engram curate apply {path} --dir {MEMORY}"), bash(clear[-1])]
        return steps[done] if done < len(steps) else ("text", "stub curated")
    if text.lstrip().startswith("FEEDBACK FROM PREVIOUS ACTION: Question") and body.get("tools"):
        n = re.search(r"Question (\d+)", text)[1]
        steps = [("Write", {"file_path": f"{MEMORY}/stub-{n}.md", "content": NOTE.replace("{n}", n)}),
                 bash(f"echo '- [Stub {n}](stub-{n}.md) - note of the stub' >> {MEMORY}/MEMORY.md")]
        return steps[done] if done < len(steps) else ("text", "noted")
    if "Queries used so far this question" in text:
        mode = os.environ.get("STUB_FAIL") if "Question 1/" in text else None
        if mode == "unreadable":
            return "text", "no JSON here"
        if mode == "slow":  # the model keeps itself busy past the time limit
            return bash("sleep 100")
        first = "FEEDBACK FROM PREVIOUS ACTION" not in text
        if first and not done and body.get("tools"):
            return bash(f"cat {MEMORY}/MEMORY.md 2>/dev/null; true")
        return "text", json.dumps({"action": "QUERY", "content": ".tables"} if first else {"action": "ANSWER", "content": "0"})
    return "text", "stub"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, data, kind="application/json", status=200, headers=None):
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        print("STUB GET", self.path.split("?")[0], flush=True)
        self.reply(b"{}")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        login = "bearer" if self.headers.get("Authorization") else "key" if self.headers.get("x-api-key") else "none"
        print("STUB POST", self.path.split("?")[0], body.get("model"), "tools" if body.get("tools") else "no-tools", login, flush=True)
        if "/v1/messages" not in self.path or "count_tokens" in self.path:
            return self.reply(b'{"input_tokens": 1}')
        if "conversational memory observer" in json.dumps(body):  # claude-mem's one request per turn that is in no queue
            if os.environ.get("STUB_FAIL") == "observation-slow":
                time.sleep(40)
            if os.environ.get("STUB_FAIL") == "observation-overload":
                return self.reply(json.dumps({"type": "error", "error": {"type": "overloaded_error", "message": "stub refuses"}}).encode(), status=529)
        mode, whole = os.environ.get("STUB_FAIL"), json.dumps(body)
        curator = mode == "curator-limit" and "engram pending clear --dir" in whole
        if mode in OBSERVER and "haiku" in str(body.get("model")) or curator or mode == "limit":  # only claude-mem's observer uses this model
            status, kind, headers = OBSERVER["observer-limit" if curator or mode == "limit" else mode]
            return self.reply(json.dumps({"type": "error", "error": {"type": kind, "message": "stub refuses"}}).encode(), status=status, headers=headers)
        if os.environ.get("STUB_FAIL", "").isdigit():  # the API refuses: 401 for a dead login, 429 for a limit
            data = json.dumps({"type": "error", "error": {"type": "authentication_error", "message": "stub refuses: invalid bearer token"}}).encode()
            return self.reply(data, status=int(os.environ["STUB_FAIL"]))
        time.sleep(float(os.environ.get("STUB_DELAY") or 1))  # a model takes time; hooks that run beside it need some
        name, content = answer(body)
        ident = f"{abs(hash(json.dumps(body))):x}"
        block, delta = {"type": "text", "text": ""}, {"type": "text_delta", "text": content}
        if name != "text":
            block = {"type": "tool_use", "id": f"toolu_{ident}", "name": name, "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(content)}
        stop = "end_turn" if name == "text" else "tool_use"
        message = {"id": f"msg_{ident}", "type": "message", "role": "assistant", "model": body.get("model"), "content": [],
                   "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 1}}
        if not body.get("stream"):
            full = {"type": "text", "text": content} if name == "text" else {**block, "input": content}
            return self.reply(json.dumps({**message, "content": [full], "stop_reason": stop}).encode())
        events = [{"type": "message_start", "message": message},
                  {"type": "content_block_start", "index": 0, "content_block": block},
                  {"type": "content_block_delta", "index": 0, "delta": delta}, {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 10}},
                  {"type": "message_stop"}]
        self.reply("".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode(), "text/event-stream")


def serve():
    server = ThreadingHTTPServer(("127.0.0.1", 443), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("/ca.pem", "/ca.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.serve_forever()


if __name__ == "__main__":
    sys.exit(serve())
