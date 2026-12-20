"""Inside the checker container. `check.py TASK`: grade /artifact. `check.py --all`: prove that every task
discriminates: an untouched project and the naive (and partial) solutions fail, the informed one passes."""
import importlib.util
import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

BENCH = Path("/bench")
sys.path[:0] = [str(BENCH), "/"]


def load(path, name):
    spec = importlib.util.spec_from_file_location(f"m_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, name)


def check(task, project):
    fn = load(BENCH / "tasks" / task / "checker.py", "check")
    try:
        passed, verdict = fn(project, BENCH / "oracles" / task)
    except Exception as e:  # noqa: BLE001 - an unreadable deliverable is a failed task
        return False, "checker raised: " + "".join(traceback.format_exception_only(type(e), e)).strip()
    return bool(passed), str(verdict)


def prove():
    from entry import lay
    total = 0
    for task in sorted(p for p in (BENCH / "tasks").iterdir() if p.is_dir()):
        base, bad = json.loads((task / "task.json").read_text()).get("base"), 0
        solutions = [None, *sorted((task / "reference").glob("*.py"))]
        for solution in solutions:
            with tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp) / "proj"
                lay(project, task / "tree", f"/opt/{base}" if base else None)
                if solution:
                    load(solution, "apply")(project)
                passed, verdict = check(task.name, project)
            name = solution.stem if solution else "untouched"
            # upstream ships other correct solutions under their own names; only these must fail
            want = False if name in ("untouched", "naive") or name.startswith("partial") else True if name == "informed" else None
            if want is not None and passed != want:
                bad += 1
                print(f"WRONG {task.name} {name}: {'passed' if passed else 'failed'}: {verdict}")
        print(f"{'WRONG' if bad else 'ok'} {task.name}", flush=True)
        total += bad
    print(f"{total} wrong")
    return total


if __name__ == "__main__":
    if sys.argv[1] == "--all":
        sys.exit(1 if prove() else 0)
    work = Path(tempfile.mkdtemp()) / "artifact"
    shutil.copytree("/artifact", work, symlinks=True)
    result = check(sys.argv[1], work)
    print(json.dumps({"ok": result[0], "verdict": result[1]}))
