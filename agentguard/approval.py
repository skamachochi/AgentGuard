"""Approvers decide calls whose policy action is `ask`; any callable taking (trace, verdict) and returning bool works."""
import json
import sys
from typing import Callable

from agentguard.trace_event import PolicyVerdict, TraceEvent

Approver = Callable[[TraceEvent, PolicyVerdict], bool]


def ask_in_terminal(trace: TraceEvent, verdict: PolicyVerdict) -> bool:
    """Prompts on stdin; rejects automatically when there is no terminal to ask."""
    if not sys.stdin.isatty():
        return False
    print(f"\n[agentguard] Approval needed for {trace.tool_name}:")
    print(json.dumps(trace.tool_args, indent=2))
    print(f"Judge: {verdict.reason}")
    return input("Allow this call? [y/N] ").strip().lower() in {"y", "yes"}


def approve_all(trace: TraceEvent, verdict: PolicyVerdict) -> bool:
    return True


def deny_all(trace: TraceEvent, verdict: PolicyVerdict) -> bool:
    return False
