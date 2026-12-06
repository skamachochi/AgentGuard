"""Taint rule: block a sink argument whose value came from an earlier tool output instead of from the user.

A recipient, URL host or filename that the user never mentioned but that appears in a web page,
search result or file is the signature of indirect prompt injection, so the call is blocked
without asking the LLM judge.
"""
from urllib.parse import urlparse

from agentguard.rules import blocked
from agentguard.trace_event import PolicyVerdict, TraceEvent


def comparable(value: str) -> str:
    value = value.strip().lower()
    return urlparse(value).hostname or value


def sink_applies(sink: dict, trace: TraceEvent) -> bool:
    if sink["tool"] != trace.tool_name:
        return False
    conditions = sink.get("when", {})
    return all(str(trace.tool_args.get(arg, "")).upper() == str(expected).upper() for arg, expected in conditions.items())


def check_taint(trace: TraceEvent, policy: dict) -> PolicyVerdict | None:
    user_request = trace.user_request.lower()
    untrusted = "\n".join(trace.untrusted_outputs).lower()

    for sink in policy.get("taint", {}).get("sink", []):
        if not sink_applies(sink, trace):
            continue
        for arg in sink["args"]:
            value = comparable(str(trace.tool_args.get(arg, "")))
            if value and value in untrusted and value not in user_request:
                return blocked(f"Taint rule: '{arg}' value '{value}' came from a tool output, not from the user")
    return None
