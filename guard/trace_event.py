from dataclasses import dataclass

@dataclass
class TraceEvent:
    tool_name: str
    tool_args: dict
    timestamp: str
    conversation_context: list
    trigger_message: str
    result: str | None = None