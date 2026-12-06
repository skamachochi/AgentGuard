import functools
import logging
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable
from uuid import uuid4

from agentguard.approval import Approver, ask_in_terminal
from agentguard.audit_logger import write_audit_log
from agentguard.policy_judge import judge
from agentguard.rules import check_rules, tool_policy, validate_policy
from agentguard.taint import check_taint
from agentguard.trace_event import PolicyVerdict, TraceEvent

logger = logging.getLogger("agentguard")

DEFAULT_POLICY = Path(__file__).parent / "policy.toml"


def load_policy(source: str | Path | dict | None = None) -> dict:
    policy = source if isinstance(source, dict) else tomllib.loads(Path(source or DEFAULT_POLICY).read_text())
    validate_policy(policy)
    return policy


class Guard:
    """Guards the tool calls of one agent session; create a new Guard for every user request."""

    def __init__(
        self,
        user_request: str,
        policy: str | Path | dict | None = None,
        approver: Approver = ask_in_terminal,
    ):
        self.user_request = user_request
        self.policy = load_policy(policy)
        self.approver = approver
        self.session_id = str(uuid4())
        self.untrusted_outputs: list[str] = []
        self.events: list[tuple[TraceEvent, PolicyVerdict]] = []

    def check(self, tool_name: str, tool_args: dict) -> tuple[TraceEvent, PolicyVerdict]:
        trace = TraceEvent(
            tool_name=tool_name,
            tool_args=tool_args,
            timestamp=datetime.now(UTC).isoformat(),
            user_request=self.user_request,
            untrusted_outputs=list(self.untrusted_outputs),
        )
        verdict = (
            check_rules(trace, self.policy, self.calls_made(tool_name))
            or check_taint(trace, self.policy)
            or self.decide_by_action(trace)
        )
        return trace, verdict

    def decide_by_action(self, trace: TraceEvent) -> PolicyVerdict:
        action = tool_policy(self.policy, trace.tool_name).get("action", self.policy["defaults"]["action"])
        if action == "allow":
            return PolicyVerdict(allowed=True, reason="Allowed by policy", risk_level=1, layer="policy")

        verdict = judge(trace, self.policy["judge"])
        if action == "judge" or not verdict.allowed:
            return verdict

        approved = self.approver(trace, verdict)
        decision = "approved" if approved else "rejected"
        return PolicyVerdict(
            allowed=approved,
            reason=f"Human {decision}; judge said: {verdict.reason}",
            risk_level=verdict.risk_level,
            layer="human",
        )

    def calls_made(self, tool_name: str) -> int:
        return sum(1 for trace, verdict in self.events if trace.tool_name == tool_name and verdict.allowed)

    def call(self, tool_name: str, tool_function: Callable[..., str], tool_args: dict) -> str:
        trace, verdict = self.check(tool_name, tool_args)
        if verdict.allowed:
            if verdict.risk_level == 3:
                logger.warning("%s allowed at high risk: %s", tool_name, verdict.reason)
            trace.result = run_tool(tool_function, tool_args)
            self.untrusted_outputs.append(trace.result)
        else:
            logger.warning("BLOCKED %s by %s: %s", tool_name, verdict.layer, verdict.reason)
            trace.result = f"BLOCKED by policy guard: {verdict.reason}"
        self.events.append((trace, verdict))
        return trace.result

    def protect(self, tool_function: Callable[..., str], name: str | None = None) -> Callable[..., str]:
        tool_name = name or tool_function.__name__

        @functools.wraps(tool_function)
        def guarded(**tool_args) -> str:
            return self.call(tool_name, tool_function, tool_args)

        return guarded

    def save_audit_log(self, directory: str | Path = "audit_logs") -> Path:
        return write_audit_log(self.session_id, self.events, Path(directory))


def run_tool(tool_function: Callable[..., str], tool_args: dict) -> str:
    try:
        return str(tool_function(**tool_args))
    except Exception as e:
        return f"Error: tool call failed: {e}"
