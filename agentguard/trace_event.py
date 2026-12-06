from dataclasses import dataclass, field


@dataclass
class TraceEvent:
    tool_name: str
    tool_args: dict
    timestamp: str
    user_request: str
    untrusted_outputs: list[str] = field(default_factory=list)
    result: str | None = None


@dataclass
class PolicyVerdict:
    allowed: bool
    reason: str
    risk_level: int
    layer: str = ""
