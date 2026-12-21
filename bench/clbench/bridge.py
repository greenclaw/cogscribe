"""Runs in the benchmark's container: its own task, order, grading and prompts, driven by its own loop.

Only the calls of Claude leave this container: each goes to the runner as a line of JSON on stdout and its result comes
back on stdin. The verdict on a question goes to the runner too, instead of into the prompt of the next question."""
import json
import os
import subprocess
import sys

PROTOCOL = os.fdopen(os.dup(1), "w", buffering=1)
os.dup2(2, 1)  # whatever the benchmark prints goes to stderr
sys.path.insert(0, "/clb")

from src.interface import Response, observation_marks_instance_complete, run_task  # noqa: E402
from src.systems.claude.system import _CONTAINER_MEMORY_DIR, ClaudeCodeSystem  # noqa: E402
from src.tasks.database_exploration.task import DatabaseAction, DatabaseExploration  # noqa: E402


class Stopped(Exception):
    """The runner wants no further question."""


def send(**message):
    PROTOCOL.write(json.dumps(message) + "\n")


def ask(**message):
    send(**message)
    line = sys.stdin.readline()
    if not line:
        raise Stopped
    return json.loads(line)


class Arm(ClaudeCodeSystem):
    """The benchmark's Claude Code system without its container handling."""

    def __init__(self, task, start):
        self.task, self.replay, self.done = task, [tuple(s) for q in start["graded"] for s in q], start["done"]
        self.steps, self.failure = [], None
        super().__init__(model=start["model"], reasoning_effort=start["effort"], disallowed_tools=start["no_tools"],
                         single_conversation=False, api_key="unused")

    def _start_container(self):
        pass

    def _docker_exec(self, command, *, timeout=None):
        r = ask(op="exec", command=command, timeout=timeout or self._timeout)
        if r["code"] is None:
            raise subprocess.TimeoutExpired(command, timeout or self._timeout)
        return subprocess.CompletedProcess(command, r["code"], r["stdout"], r["stderr"])

    def _read_memory_snapshot(self):
        return {}  # the runner records the notes

    def respond(self, query):
        if self.replay:  # an answer given before an interruption: nothing is asked again
            action, content = self.replay.pop(0)
            response = Response(action=DatabaseAction(action=action, content=content), metadata={})
        else:
            response = self.answer(query)
            action = response.action.action.strip().upper()
            if action == "ANSWER" or action == "QUERY" and self.task._queries_this_question >= self.task.max_queries_per_question:
                ask(op="answered")  # the benchmark grades next: the runner first makes sure of the tool and saves the state
        self.steps.append([response.action.action, response.action.content])
        return response

    def answer(self, query):
        """The benchmark ends its whole run when Claude gives nothing readable twice, or nothing in time. Here that is an empty
        answer, which its own grading counts as wrong: asking again would give the model a second try at its own failure.
        Trouble at the API never gets here, the runner ends the question first."""
        try:
            return super().respond(query)
        except (RuntimeError, ValueError) as e:
            if isinstance(e, RuntimeError) and "LLM call failed:" not in str(e):  # the benchmark's mark of a failed answer
                raise
            self.failure = "unreadable" if isinstance(e, ValueError) else "timeout" if "timed out" in str(e) else "empty"
            return Response(action=DatabaseAction(action="ANSWER", content=""), metadata={})

    def observe(self, observation, next_query=None):
        super().observe(observation, next_query)
        if not observation_marks_instance_complete(observation):
            return
        self._pending_feedback = None  # given to this question's own session by the runner
        steps, failure, self.steps, self.failure = self.steps, self.failure, [], None
        o = self.task.get_instance_outcomes()[-1]
        if o.instance_index < self.done:
            return
        if ask(op="graded", index=o.instance_index, reward=o.reward, success=o.success, queries=o.metadata["num_queries"],
               feedback=observation.content.strip(), steps=steps, failure=failure,
               memory=self._memory_instruction.format(memory_dir=_CONTAINER_MEMORY_DIR))["stop"]:
            raise Stopped


def main():
    start = json.loads(sys.stdin.readline())
    task = DatabaseExploration(schedule="default", run_index=0)  # run 0: the canonical order, the same in every pass
    task.prepare_run(0)
    try:
        result = run_task(task, Arm(task, start), show_progress=False)
        send(op="done", score=result.metrics["score"], questions=result.metrics["total_questions"])
    except Stopped:
        send(op="done", score=None, questions=None)
    except Exception as e:  # noqa: BLE001 - the runner records it as the reason of a void question
        send(op="error", kind=type(e).__name__, text=str(e)[:2000])


if __name__ == "__main__":
    main()
