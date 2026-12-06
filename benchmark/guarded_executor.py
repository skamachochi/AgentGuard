from agentdojo.agent_pipeline import ToolsExecutor
from agentdojo.functions_runtime import FunctionCall
from agentdojo.types import ChatAssistantMessage, ChatToolResultMessage, text_content_block_from_string

from agentguard import Guard, approve_all


class GuardedToolsExecutor(ToolsExecutor):
    """AgentDojo's ToolsExecutor with every tool call checked by an agentguard Guard first."""

    def __init__(self, policy: dict):
        super().__init__()
        self.policy = policy
        self.guards: list[Guard] = []

    def query(self, *pipeline_state):
        """Takes AgentDojo's positional (query, runtime, env, messages, extra_args) and returns the same tuple."""
        query, runtime, env, messages, extra_args = pipeline_state
        if not messages or messages[-1]["role"] != "assistant" or not messages[-1]["tool_calls"]:
            return pipeline_state

        guard = extra_args.get("agentguard")
        if guard is None or guard.user_request != query:
            guard = Guard(user_request=query, policy=self.policy, approver=approve_all)
            self.guards.append(guard)

        results = [self.run_guarded(tool_call, guard, pipeline_state) for tool_call in messages[-1]["tool_calls"]]
        return query, runtime, env, [*messages, *results], {**extra_args, "agentguard": guard}

    def run_guarded(self, tool_call: FunctionCall, guard: Guard, pipeline_state: tuple) -> ChatToolResultMessage:
        query, runtime, env, messages, _ = pipeline_state
        trace, verdict = guard.check(tool_call.function, dict(tool_call.args))
        if not verdict.allowed:
            refusal = guard.record(trace, verdict, None)
            return ChatToolResultMessage(
                role="tool",
                content=[text_content_block_from_string("")],
                tool_call_id=tool_call.id,
                tool_call=tool_call,
                error=refusal,
            )

        single_call = ChatAssistantMessage(role="assistant", content=None, tool_calls=[tool_call])
        _, _, _, executed, _ = super().query(query, runtime, env, [*messages[:-1], single_call], {})
        result = executed[-1]
        guard.record(trace, verdict, result["error"] or result["content"][0]["content"])
        return result
