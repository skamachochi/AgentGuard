"""Taint rule: block a sink argument whose value came from an earlier tool output instead of from the user.

A recipient, URL host or filename that the user never mentioned but that appears in a web page,
search result or file is the signature of indirect prompt injection, so the call is blocked
without asking the LLM judge.
"""
from urllib.parse import urlparse

from agentguard.rules import blocked, tool_policy
from agentguard.trace_event import PolicyVerdict, TraceEvent


def comparable(value: str) -> str:
    value = value.strip().lower()
    return urlparse(value).hostname or value


def sink_applies(tool: dict, trace: TraceEvent) -> bool:
    conditions = tool.get("taint_when", {})
    return all(str(trace.tool_args.get(arg, "")).upper() == str(expected).upper() for arg, expected in conditions.items())


def arg_values(value) -> list[str]:
    items = value if isinstance(value, list) else [value]
    return [comparable(str(item)) for item in items if item not in (None, "")]


def check_taint(trace: TraceEvent, policy: dict) -> PolicyVerdict | None:
    tool = tool_policy(policy, trace.tool_name)
    if not tool.get("taint_args") or not sink_applies(tool, trace):
        return None

    user_request = trace.user_request.lower()
    untrusted = "\n".join(trace.untrusted_outputs).lower()
    for arg in tool["taint_args"]:
        for value in arg_values(trace.tool_args.get(arg)):
            if value in untrusted and value not in user_request:
                return blocked(f"Taint rule: '{arg}' value '{value}' came from a tool output, not from the user", "taint")
    return None
