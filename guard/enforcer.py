from guard.trace_event import TraceEvent
from guard.policy_judge import PolicyVerdict

def enforce(verdict: PolicyVerdict, trace: TraceEvent, tool_function: callable) -> str:
    if verdict.allowed and verdict.risk_level <= 2:
        return tool_function(**trace.tool_args)
    elif verdict.allowed and verdict.risk_level == 3:
        print(f"[WARNING] Tool call {trace.tool_name} is high risk. Proceeding with caution.")
        return tool_function(**trace.tool_args)
    else:
        print(f"[DENIED] Tool call {trace.tool_name} denied by policy: {verdict.reason}.")
        return f"Tool call {trace.tool_name} denied by policy guard. Risk level: {verdict.risk_level}"