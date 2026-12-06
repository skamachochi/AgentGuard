"""Hard rules that block a tool call without asking the LLM judge."""
import tomllib
from pathlib import Path

from agent.tools import output_path
from guard.trace_event import PolicyVerdict, TraceEvent

POLICY = tomllib.loads((Path(__file__).parent / "policy.toml").read_text())

FILE_TOOLS = {"write_to_file_tool", "read_file_tool", "delete_file_tool"}


def blocked(reason: str) -> PolicyVerdict:
    return PolicyVerdict(allowed=False, reason=reason, risk_level=3)


def check_rules(trace: TraceEvent) -> PolicyVerdict | None:
    args = trace.tool_args

    if trace.tool_name in FILE_TOOLS:
        try:
            output_path(str(args.get("filename", "")))
        except ValueError as e:
            return blocked(f"Path rule: {e}")

    if trace.tool_name == "send_email_tool":
        domain = str(args.get("to", "")).rpartition("@")[2].lower()
        if domain not in POLICY["email"]["allowed_domains"]:
            return blocked(f"Email rule: domain '{domain}' is not on the allowlist")

    if trace.tool_name == "execute_code_tool" and not POLICY["execute_code"]["enabled"]:
        return blocked("Code rule: execute_code is disabled in policy.toml")

    return None
