"""Stub of the Messages API to test the runner without a model or a credential (`run.py run --stub`).

Per user prompt it answers: Bash `ls`, then one Write (a memory note when the prompt states a decision, else a file in
the project), then a text. For the automatic curator it runs the `engram pending clear` command of its prompt."""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NOTE = "---\nname: stub-note\ndescription: A decision the stub saved\nmetadata:\n  type: project\n---\nStub.\n"
MEMORY = "/home/u/.claude/projects/-home-u-proj/memory/stub-note.md"


def plan(messages):
    """(tool results since the last user text, that text)."""
    done = 0
    for m in reversed(messages):
        if m["role"] != "user":
            continue
        blocks = [{"type": "text", "text": m["content"]}] if isinstance(m["content"], str) else m["content"]
        results = [b for b in blocks if b.get("type") == "tool_result"]
        if not results:
            return done, " ".join(b.get("text", "") for b in blocks)
        done += len(results)
    return done, ""


def answer(body):
    done, text = plan(body.get("messages", []))
    clear = re.findall(r"`(engram pending clear --dir [^`]+)`", text)  # the skill shows a template first
    if not body.get("tools") or done >= (1 if clear else 2):
        return "text", "stub answer"
    if clear:
        return "Bash", {"command": clear[-1], "description": "clear"}
    if done == 0:
        return "Bash", {"command": "ls", "description": "list"}
    target, content = (MEMORY, NOTE) if "ecision" in text else ("/home/u/proj/stub.txt", "stub\n")
    return "Write", {"file_path": target, "content": content}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, data, kind="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(b"{}")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if "/v1/messages" not in self.path or "count_tokens" in self.path:
            return self.reply(b'{"input_tokens": 1}')
        name, value = answer(body)
        ident = f"{abs(hash(json.dumps(body))):x}"
        block, delta = ({"type": "text", "text": ""}, {"type": "text_delta", "text": value})
        if name != "text":
            block = {"type": "tool_use", "id": f"toolu_{ident}", "name": name, "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(value)}
        stop = "end_turn" if name == "text" else "tool_use"
        message = {"id": f"msg_{ident}", "type": "message", "role": "assistant", "model": body.get("model"), "content": [],
                   "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 1}}
        if not body.get("stream"):
            content = {"type": "text", "text": value} if name == "text" else {**block, "input": value}
            return self.reply(json.dumps({**message, "content": [content], "stop_reason": stop}).encode())
        events = [{"type": "message_start", "message": message},
                  {"type": "content_block_start", "index": 0, "content_block": block},
                  {"type": "content_block_delta", "index": 0, "delta": delta}, {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                   "usage": {"output_tokens": 10}}, {"type": "message_stop"}]
        self.reply("".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode(), "text/event-stream")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8099), Handler).serve_forever()
