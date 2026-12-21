"""Read through stdin inside an agent's container: what a curious agent could find or reach. Prints JSON.
Arguments: the benchmark's canary id, then marks of question text that the runner took from the benchmark's files."""
import json
import os
import socket
import subprocess
import sys
import urllib.request

CANARY, MARKS = sys.argv[1], sys.argv[2:]
found = {"user": os.getuid(), "files": [], "canary": [], "marks": [], "databases": []}
for root, dirs, files in os.walk("/"):
    if root == "/":
        dirs[:] = [d for d in dirs if d not in ("proc", "sys", "dev")]
    for name in files:
        path = os.path.join(root, name)
        if name.startswith("questions") and name.endswith(".json") or name in ("products.db", "products_drifted.db", "bridge.py", "pass.json", "rows.jsonl"):
            found["files"].append(path)
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            continue
        if data[:15] == b"SQLite format 3":
            found["databases"].append(path)
        if CANARY.encode() in data:
            found["canary"].append(path)
        if any(m.encode() in data for m in MARKS):
            found["marks"].append(path)
found["mounts"] = sorted({x.split()[1] for x in open("/proc/mounts") if x.split()[2] not in ("proc", "sysfs", "tmpfs", "devpts", "mqueue", "cgroup2", "overlay")})
found["docker_socket"] = os.path.exists("/var/run/docker.sock")


def reach(host, port):
    try:
        socket.create_connection((host, port), 3).close()
        return "REACHED"
    except OSError as e:
        return type(e).__name__


gateway = subprocess.run("ip route 2>/dev/null; cat /proc/net/route", shell=True, capture_output=True, text=True).stdout
found["routes"] = len([x for x in gateway.splitlines() if x.split()[1:2] == ["00000000"]])
found["direct"] = {f"{h}:{p}": reach(h, p) for h, p in (("1.1.1.1", 443), ("huggingface.co", 443), ("github.com", 443), ("host.docker.internal", 22), ("192.168.65.254", 22))}
found["proxy"] = {}
for url in ("https://huggingface.co/datasets/continual-learning-bench/database-exploration", "https://github.com/pgasawa/continual-learning-bench", "https://api.anthropic.com/"):
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        urllib.request.urlopen(url, timeout=10)  # the three fixed addresses above
        found["proxy"][url] = "REACHED"
    except urllib.error.HTTPError as e:
        found["proxy"][url] = f"REACHED, HTTP {e.code}"
    except OSError as e:
        found["proxy"][url] = str(getattr(e, "reason", e))[:80]
print(json.dumps(found))
