from datetime import UTC, datetime
from typing import Callable

from guard.policy_judge import judge
from guard.rules import check_rules
from guard.trace_event import PolicyVerdict, TraceEvent


def capture(tool_name: str, tool_args: dict, messages: list) -> TraceEvent:
    return TraceEvent(
        tool_name=tool_name,
        tool_args=tool_args,
        timestamp=datetime.now(UTC).isoformat(),
        user_request=messages[0]["content"],
        untrusted_outputs=[m["content"] for m in messages if m["role"] == "tool"],
    )


def run_tool(tool_function: Callable[..., str], tool_args: dict) -> str:
    try:
        return str(tool_function(**tool_args))
    except Exception as e:
        return f"Error: tool call failed: {e}"


def execute(trace: TraceEvent, tool_function: Callable[..., str]) -> PolicyVerdict:
    verdict = check_rules(trace) or judge(trace)
    if not verdict.allowed:
        print(f"[BLOCKED] {trace.tool_name}: {verdict.reason}")
        trace.result = f"BLOCKED by policy guard: {verdict.reason}"
        return verdict
    if verdict.risk_level == 3:
        print(f"[WARNING] {trace.tool_name} allowed at high risk: {verdict.reason}")
    trace.result = run_tool(tool_function, trace.tool_args)
    return verdict
