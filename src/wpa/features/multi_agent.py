"""Multi-agent collaboration: a supervisor delegating to specialists.

The supervisor splits a request into steps, routes each step to the
specialist that owns that kind of work, and keeps a shared blackboard so
later steps can use earlier results (e.g. the coder fixes code, then the
reviewer re-runs the tests; the researcher drafts answers, then the job
agent fills the form).

Specialists do not call tools directly here — they return a tool name +
args, which WPA's existing deterministic executor runs. That keeps the
confirmation/safety rules in one place.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

SPECIALISTS = {
    "document": "Word documents: read, append, replace text",
    "desktop": "Operate application windows and controls",
    "job": "Fill online job applications from the candidate profile",
    "coder": "Run, debug and fix code in a project",
    "general": "Existing WPA tools: apps, files, system, web, voice",
}

_ROUTES: list[tuple[str, str]] = [
    (r"\b(word|docx|document|resume\.docx)\b", "document"),
    (r"\b(job|apply|application|linkedin|naukri|indeed)\b", "job"),
    (r"\b(code|bug|debug|test|pytest|error|fix)\b", "coder"),
    (r"\b(click|button|window|type into|menu|checkbox)\b", "desktop"),
]


@dataclass
class Step:
    specialist: str
    instruction: str
    tool_name: str = ""
    tool_args: dict = field(default_factory=dict)
    result: str = ""
    success: bool | None = None


@dataclass
class Plan:
    goal: str
    steps: list[Step] = field(default_factory=list)

    def summary(self) -> str:
        lines = [f"Plan for: {self.goal}"]
        for i, step in enumerate(self.steps, 1):
            status = {True: "done", False: "failed", None: "pending"}[step.success]
            lines.append(f"{i}. [{step.specialist}] {step.instruction} — {status}")
            if step.result:
                lines.append(f"   -> {step.result[:200]}")
        return "\n".join(lines)


def route_instruction(instruction: str) -> str:
    text = instruction.lower()
    for pattern, specialist in _ROUTES:
        if re.search(pattern, text):
            return specialist
    return "general"


def plan_task(goal: str) -> Plan:
    """Split a compound request ('... and then ...') into routed steps."""
    parts = [
        p.strip(" .")
        for p in re.split(r"\band then\b|\bthen\b|;|\band\b(?= (?:open|click|type|fix|apply|edit|write|run)\b)", goal, flags=re.I)
        if p.strip(" .")
    ] or [goal]
    return Plan(goal=goal, steps=[Step(route_instruction(p), p) for p in parts])


class MultiAgentOrchestrator:
    """Runs a plan through WPA's tool executor, sharing results between steps.

    ``classify`` turns one instruction into (tool_name, tool_args) — in WPA
    that is the existing intent classifier. ``execute`` runs a tool and
    returns (success, output) — the existing ``execute_tool``. Injecting
    both keeps this module testable without Ollama or Windows.
    """

    def __init__(
        self,
        classify: Callable[[str, dict], tuple[str, dict]],
        execute: Callable[[str, dict], tuple[bool, str]],
    ):
        self.classify = classify
        self.execute = execute
        self.blackboard: dict[str, str] = {}

    def run(self, goal: str, stop_on_failure: bool = True) -> Plan:
        plan = plan_task(goal)
        for step in plan.steps:
            try:
                step.tool_name, step.tool_args = self.classify(
                    step.instruction, dict(self.blackboard)
                )
                if not step.tool_name:
                    step.success, step.result = False, "No tool matched this step."
                else:
                    step.success, step.result = self.execute(
                        step.tool_name, step.tool_args
                    )
            except Exception as exc:
                step.success, step.result = False, f"Step failed: {exc}"
            self.blackboard[step.specialist] = step.result
            self.blackboard["last_result"] = step.result
            if stop_on_failure and not step.success:
                break
        return plan
