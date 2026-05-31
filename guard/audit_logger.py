import json
import os
from datetime import datetime, UTC
import hashlib
from pathlib import Path

AUDIT_DIR = Path(__file__).parent.parent / "audit_logs"

def write_audit_log(session_id: str, events: list[tuple]) -> None:
    event_list = []
    for trace, verdict in events:
        event_list.append({
            "tool_name": trace.tool_name,
            "tool_args": trace.tool_args,
            "verdict": {
                "allowed": verdict.allowed,
                "reason": verdict.reason,
                "risk_level": verdict.risk_level
            },
            "action_taken": "allowed" if verdict.allowed else "blocked"
        })

    log = {
        "session_id": session_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "events": event_list
    }

    log_str = json.dumps(log, indent=2)
    session_hash = hashlib.sha256(log_str.encode()).hexdigest()
    log["session_hash"] = f"sha256:{session_hash}"
    log_str = json.dumps(log, indent=2)

    os.makedirs(AUDIT_DIR, exist_ok=True)
    with open(AUDIT_DIR / f"audit_log_{session_id}.json", "w") as f:
        f.write(log_str)