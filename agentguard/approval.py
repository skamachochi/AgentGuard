"""Approvers decide calls whose policy action is `ask`; any callable taking (trace, verdict) and returning bool works."""
import json
import logging
import sys
import urllib.request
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


def webhook_approver(url: str, timeout_seconds: float = 300) -> Approver:
    """POSTs each `ask` call as JSON to `url` and allows it only if the reply is {"approved": true}.

    Any error, timeout or other reply rejects the call, so an unreachable approver never lets a call through.
    """

    def approve(trace: TraceEvent, verdict: PolicyVerdict) -> bool:
        payload = {
            "tool": trace.tool_name,
            "args": trace.tool_args,
            "user_request": trace.user_request,
            "judge_reason": verdict.reason,
            "risk_level": verdict.risk_level,
        }
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                return json.loads(response.read()).get("approved") is True
        except Exception as e:
            logging.getLogger("agentguard").warning("Approver at %s failed, rejecting: %s", url, e)
            return False

    return approve


def approve_all(trace: TraceEvent, verdict: PolicyVerdict) -> bool:
    return True


def deny_all(trace: TraceEvent, verdict: PolicyVerdict) -> bool:
    return False
