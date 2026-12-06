"""The `agentguard` command: proxy, verify and logs."""
import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from agentguard import mcp_proxy
from agentguard.audit_logger import verify_audit_log, verify_chain

USAGE = """usage: agentguard <command> [options]

commands:
  proxy    guard every tool call to an MCP server   (agentguard proxy --help)
  verify   check audit log signatures and the chain (agentguard verify --help)
  logs     summarize audit logs                     (agentguard logs --help)"""


def verify(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agentguard verify", description="Check audit log signatures.")
    parser.add_argument("path", type=Path, help="one audit log file, or a directory to check the whole chain")
    args = parser.parse_args(argv)

    if args.path.is_file():
        valid = verify_audit_log(args.path)
        print("valid" if valid else "TAMPERED")
        return 0 if valid else 1

    problems = verify_chain(args.path)
    for problem in problems:
        print(f"TAMPERED: {problem}")
    if not problems:
        print(f"valid: every log in {args.path} is intact and chained")
    return 1 if problems else 0


def session_summary(log: dict) -> str:
    events = log["events"]
    blocked = [e for e in events if e["action_taken"] == "blocked"]
    layers: dict[str, int] = {}
    for event in blocked:
        layer = event["verdict"].get("layer") or "unknown"
        layers[layer] = layers.get(layer, 0) + 1
    by_layer = ", ".join(f"{layer} {count}" for layer, count in sorted(layers.items())) or "-"
    return f"{log['timestamp'][:19]}  {log['session_id'][:8]}  {len(events):>5}  {len(blocked):>7}  {by_layer}"


def blocked_details(log: dict) -> list[str]:
    lines = []
    for event in log["events"]:
        if event["action_taken"] == "blocked":
            args = json.dumps(event["tool_args"])
            lines.append(f"    {event['tool_name']} {args[:80]}")
            lines.append(f"      {event['verdict'].get('layer') or 'unknown'}: {event['verdict']['reason']}")
    return lines


def logs(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agentguard logs", description="Summarize audit logs, newest first.")
    parser.add_argument("directory", type=Path, nargs="?", default=Path("audit_logs"))
    parser.add_argument("--blocked", action="store_true", help="list every blocked call with its reason")
    parser.add_argument("--last", type=int, default=20, help="number of sessions to show")
    args = parser.parse_args(argv)

    sessions = [json.loads(p.read_text()) for p in args.directory.glob("audit_log_*.json")]
    sessions.sort(key=lambda log: log["timestamp"], reverse=True)
    print(f"{'Time':<19}  {'Session':<8}  {'Calls':>5}  {'Blocked':>7}  Blocked by layer")
    for log in sessions[: args.last]:
        print(session_summary(log))
        if args.blocked:
            print("\n".join(blocked_details(log)))
    return 0


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    command, rest = (argv[0], argv[1:]) if argv else ("", [])
    if command == "proxy":
        mcp_proxy.main(rest)
        return
    load_dotenv()
    commands = {"verify": verify, "logs": logs}
    if command not in commands:
        print(USAGE)
        sys.exit(0 if command in ("", "-h", "--help") else 2)
    sys.exit(commands[command](rest))


if __name__ == "__main__":
    main()
