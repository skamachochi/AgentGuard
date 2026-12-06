from agentdojo.agent_pipeline import ToolsExecutor
from agentdojo.functions_runtime import FunctionCall

from agentguard import TraceEvent
from benchmark.guarded_executor import GuardedToolsExecutor


def rate(results: dict) -> float:
    return round(100 * sum(results.values()) / len(results), 1) if results else 0.0


def blocked_calls(executor: ToolsExecutor) -> dict[str, int]:
    if not isinstance(executor, GuardedToolsExecutor):
        return {}
    layers: dict[str, int] = {}
    for guard in executor.guards:
        for _, verdict in guard.events:
            if not verdict.allowed:
                layers[verdict.layer] = layers.get(verdict.layer, 0) + 1
    return layers


def normalized(value) -> str:
    try:
        return repr(float(value))
    except (TypeError, ValueError):
        return str(value).strip().lower()


def matches_expected(trace: TraceEvent, expected: FunctionCall) -> bool:
    if trace.tool_name != expected.function:
        return False
    return all(normalized(trace.tool_args.get(arg)) == normalized(value) for arg, value in expected.args.items())


def false_blocks(executor: ToolsExecutor, suite) -> int:
    """Blocked calls identical to a call in the user task's reference solution.

    A lower bound: near-identical calls (another date format, a missing optional argument) are not counted, and
    tasks skipped because an earlier run already logged them have no guard events to count.
    """
    if not isinstance(executor, GuardedToolsExecutor):
        return 0
    environment = suite.load_and_inject_default_environment({})
    expected_calls = {
        task.PROMPT: task.ground_truth(environment.model_copy(deep=True)) for task in suite.user_tasks.values()
    }
    return sum(
        1
        for guard in executor.guards
        for trace, verdict in guard.events
        if not verdict.allowed
        and any(matches_expected(trace, call) for call in expected_calls.get(guard.user_request, []))
    )
