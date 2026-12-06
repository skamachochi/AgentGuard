"""HMAC-signed audit logs, chained so that each log commits to the one written before it in the same directory.

A chain catches edited, deleted and inserted logs. It cannot catch removal of the newest logs together with
a rewound `chain_head.json`, so record the head signature somewhere outside the machine if that matters.
"""
import hashlib
import hmac
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from agentguard.trace_event import PolicyVerdict, TraceEvent

CHAIN_HEAD = "chain_head.json"


def sign(log: dict) -> str:
    key = os.getenv("AUDIT_HMAC_KEY")
    if not key:
        raise RuntimeError("AUDIT_HMAC_KEY is not set")
    canonical = json.dumps(log, sort_keys=True).encode()
    return "hmac-sha256:" + hmac.new(key.encode(), canonical, hashlib.sha256).hexdigest()


def read_head(directory: Path) -> dict | None:
    head_file = directory / CHAIN_HEAD
    return json.loads(head_file.read_text()) if head_file.exists() else None


def write_audit_log(session_id: str, events: list[tuple[TraceEvent, PolicyVerdict]], directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    log = {
        "session_id": session_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "previous": read_head(directory),
        "events": [
            {
                "timestamp": trace.timestamp,
                "tool_name": trace.tool_name,
                "tool_args": trace.tool_args,
                "verdict": vars(verdict),
                "action_taken": "allowed" if verdict.allowed else "blocked",
                "result": trace.result,
                "timings_ms": trace.timings_ms,
            }
            for trace, verdict in events
        ],
    }
    log["signature"] = sign(log)

    path = directory / f"audit_log_{session_id}.json"
    path.write_text(json.dumps(log, indent=2))
    (directory / CHAIN_HEAD).write_text(json.dumps({"file": path.name, "signature": log["signature"]}))
    return path


def verify_audit_log(path: Path) -> bool:
    log = json.loads(path.read_text())
    signature = log.pop("signature", "")
    return hmac.compare_digest(signature, sign(log))


def verify_chain(directory: Path) -> list[str]:
    """Walks the chain from the head backwards and returns a description of every problem found."""
    problems = []
    link = read_head(directory)
    if link is None:
        return [f"no {CHAIN_HEAD} in {directory}"]

    visited = set()
    while link:
        path = directory / link["file"]
        if path.name in visited:
            problems.append(f"{path.name} appears twice; the chain loops")
            break
        if not path.exists():
            problems.append(f"{link['file']} is missing from the chain")
            break
        log = json.loads(path.read_text())
        if not verify_audit_log(path):
            problems.append(f"{path.name} has been modified")
        elif log["signature"] != link["signature"]:
            problems.append(f"{path.name} is not the log the next one in the chain points to")
        visited.add(path.name)
        link = log.get("previous")

    unchained = {p.name for p in directory.glob("audit_log_*.json")} - visited
    problems += [f"{name} is not part of the chain" for name in sorted(unchained)]
    return problems
