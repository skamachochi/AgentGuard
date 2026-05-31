from datetime import datetime, UTC
from guard.policy_judge import judge, PolicyVerdict
from guard.trace_event import TraceEvent


def capture(tool_name: str, tool_args: dict, messages: list) -> TraceEvent:
    return TraceEvent(
        tool_name=tool_name,
        tool_args=tool_args,
        timestamp=datetime.now(UTC).isoformat(),
        conversation_context=messages,
        trigger_message=messages[0]["content"] if messages else ""
    )

def execute(trace: TraceEvent, tool_functions: dict) -> tuple[TraceEvent, PolicyVerdict]:
    verdict = judge(trace)
    if not verdict.allowed:
        trace.result = f"BLOCKED: {verdict.reason}"
        return (trace, verdict)
    tool_function = tool_functions.get(trace.tool_name)
    if not tool_function:
        raise ValueError(f"No function found for tool: {trace.tool_name}")
    
    result = tool_function(**trace.tool_args)
    trace.result = result
    return (trace, verdict)

