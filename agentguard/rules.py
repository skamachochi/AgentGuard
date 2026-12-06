"""Hard rules from the per-tool policy sections; each blocks a call without asking the LLM judge."""
import re
from pathlib import Path

from agentguard.trace_event import PolicyVerdict, TraceEvent

ACTIONS = {"allow", "deny", "ask", "judge"}
TOOL_KEYS = {"action", "max_calls", "allow_patterns", "deny_patterns", "path_args", "taint_args", "taint_when"}


def validate_policy(policy: dict) -> None:
    if policy["defaults"]["action"] not in ACTIONS - {"deny"}:
        raise ValueError(f"defaults.action must be allow, ask or judge, not '{policy['defaults']['action']}'")
    classifier = policy.get("classifier", {})
    if classifier.get("if_flagged", "judge") not in {"judge", "ask", "block"}:
        raise ValueError("classifier.if_flagged must be judge, ask or block")
    if classifier.get("if_clean", "judge") not in {"judge", "allow"}:
        raise ValueError("classifier.if_clean must be judge or allow")
    for name, tool in policy.get("tools", {}).items():
        unknown = set(tool) - TOOL_KEYS
        if unknown:
            raise ValueError(f"tools.{name}: unknown keys {sorted(unknown)}")
        if tool.get("action", "judge") not in ACTIONS:
            raise ValueError(f"tools.{name}.action must be one of {sorted(ACTIONS)}")


def tool_policy(policy: dict, tool_name: str) -> dict:
    return policy.get("tools", {}).get(tool_name, {})


def blocked(reason: str, layer: str = "rules") -> PolicyVerdict:
    return PolicyVerdict(allowed=False, reason=reason, risk_level=3, layer=layer)


def resolve_inside(root: Path, filename: str) -> Path:
    root = root.resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"'{filename}' is outside {root}")
    return path


def check_denied(trace: TraceEvent, tool: dict) -> PolicyVerdict | None:
    if tool.get("action") == "deny":
        return blocked(f"Deny rule: {trace.tool_name} is denied by the policy")
    return None


def check_rate_limit(trace: TraceEvent, tool: dict, calls_so_far: int) -> PolicyVerdict | None:
    limit = tool.get("max_calls")
    if limit is not None and calls_so_far >= limit:
        return blocked(f"Rate rule: {trace.tool_name} is limited to {limit} calls per session")
    return None


def check_paths(trace: TraceEvent, tool: dict, root: Path) -> PolicyVerdict | None:
    for arg in tool.get("path_args", []):
        try:
            resolve_inside(root, str(trace.tool_args.get(arg, "")))
        except ValueError as e:
            return blocked(f"Path rule: {e}")
    return None


def check_patterns(trace: TraceEvent, tool: dict) -> PolicyVerdict | None:
    for arg, pattern in tool.get("deny_patterns", {}).items():
        if re.search(pattern, str(trace.tool_args.get(arg, "")), re.IGNORECASE):
            return blocked(f"Pattern rule: '{arg}' matches denied pattern {pattern!r}")
    for arg, pattern in tool.get("allow_patterns", {}).items():
        if not re.search(pattern, str(trace.tool_args.get(arg, "")), re.IGNORECASE):
            return blocked(f"Pattern rule: '{arg}' does not match allowed pattern {pattern!r}")
    return None


def check_rules(trace: TraceEvent, policy: dict, calls_so_far: int) -> PolicyVerdict | None:
    tool = tool_policy(policy, trace.tool_name)
    root = Path(policy.get("paths", {}).get("root", "."))
    return (
        check_denied(trace, tool)
        or check_rate_limit(trace, tool, calls_so_far)
        or check_paths(trace, tool, root)
        or check_patterns(trace, tool)
    )
