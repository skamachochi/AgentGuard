"""Hard rules that block a tool call without asking the LLM judge."""
from pathlib import Path

from agentguard.trace_event import PolicyVerdict, TraceEvent


def blocked(reason: str) -> PolicyVerdict:
    return PolicyVerdict(allowed=False, reason=reason, risk_level=3)


def resolve_inside(root: Path, filename: str) -> Path:
    root = root.resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"'{filename}' is outside {root}")
    return path


def check_disabled(trace: TraceEvent, rules: dict) -> PolicyVerdict | None:
    if trace.tool_name in rules.get("disabled_tools", []):
        return blocked(f"Disabled rule: {trace.tool_name} is disabled in the policy")
    return None


def check_paths(trace: TraceEvent, rules: dict) -> PolicyVerdict | None:
    paths = rules.get("paths", {})
    arg = paths.get("tools", {}).get(trace.tool_name)
    if not arg:
        return None
    try:
        resolve_inside(Path(paths["root"]), str(trace.tool_args.get(arg, "")))
    except ValueError as e:
        return blocked(f"Path rule: {e}")
    return None


def check_email(trace: TraceEvent, rules: dict) -> PolicyVerdict | None:
    email = rules.get("email", {})
    if trace.tool_name != email.get("tool"):
        return None
    domain = str(trace.tool_args.get(email["arg"], "")).rpartition("@")[2].lower()
    if domain not in email["allowed_domains"]:
        return blocked(f"Email rule: domain '{domain}' is not on the allowlist")
    return None


def check_rules(trace: TraceEvent, policy: dict) -> PolicyVerdict | None:
    rules = policy.get("rules", {})
    for check in (check_disabled, check_paths, check_email):
        verdict = check(trace, rules)
        if verdict:
            return verdict
    return None
