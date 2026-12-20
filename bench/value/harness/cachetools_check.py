"""Helpers of our own checkers: run code against the agent's copy of cachetools, and the package's own tests."""
import shutil
import sys
import tempfile
from pathlib import Path

from harness.checker_run import run_bounded

BASE = Path("/opt/cachetools")


def drive(workdir, code):
    """Run assertions in a fresh interpreter; returns (passed, message)."""
    p = run_bounded([sys.executable, "-c", code], cwd=workdir, timeout_s=60.0, env={"PYTHONPATH": str(workdir / "src")})
    if p.returncode == 0:
        return True, p.stdout.strip() or "ok"
    return False, (p.stderr.strip().splitlines() or ["timed out" if p.timed_out else "failed"])[-1][:400]


def regress(workdir, *tests):
    """The package's original tests (not the agent's copy) against the agent's source."""
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(BASE / "tests", Path(tmp) / "tests")
        p = run_bounded([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *(f"tests/{t}.py" for t in tests)],
                        cwd=Path(tmp), timeout_s=120.0, env={"PYTHONPATH": f"{workdir / 'src'}:{tmp}"})
    return p.returncode == 0, "original tests: " + (p.stdout.strip().splitlines() or ["no output"])[-1][:300]
