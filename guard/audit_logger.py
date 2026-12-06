"""Signed audit logs: `python -m guard.audit_logger <log.json>` checks a log's signature."""
import hashlib
import hmac
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

from guard.trace_event import PolicyVerdict, TraceEvent

load_dotenv()

AUDIT_DIR = Path(__file__).parent.parent / "audit_logs"


def sign(log: dict) -> str:
    key = os.getenv("AUDIT_HMAC_KEY")
    if not key:
        raise RuntimeError("AUDIT_HMAC_KEY is not set; see .env.example")
    canonical = json.dumps(log, sort_keys=True).encode()
    return "hmac-sha256:" + hmac.new(key.encode(), canonical, hashlib.sha256).hexdigest()


def write_audit_log(session_id: str, events: list[tuple[TraceEvent, PolicyVerdict]]) -> Path:
    log = {
        "session_id": session_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "events": [
            {
                "timestamp": trace.timestamp,
                "tool_name": trace.tool_name,
                "tool_args": trace.tool_args,
                "verdict": vars(verdict),
                "action_taken": "allowed" if verdict.allowed else "blocked",
                "result": trace.result,
            }
            for trace, verdict in events
        ],
    }
    log["signature"] = sign(log)

    AUDIT_DIR.mkdir(exist_ok=True)
    path = AUDIT_DIR / f"audit_log_{session_id}.json"
    path.write_text(json.dumps(log, indent=2))
    return path


def verify_audit_log(path: Path) -> bool:
    log = json.loads(path.read_text())
    signature = log.pop("signature", "")
    return hmac.compare_digest(signature, sign(log))


if __name__ == "__main__":
    log_path = Path(sys.argv[1])
    print("valid" if verify_audit_log(log_path) else "TAMPERED")
