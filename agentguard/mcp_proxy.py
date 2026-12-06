"""MCP stdio proxy: `agentguard-proxy [options] -- <server command>` guards every tools/call to that server.

Messages are relayed unchanged in both directions, except that each tools/call request is checked
first (blocked calls are answered by the proxy and never reach the server) and each tool result is
recorded as untrusted output for later checks.
"""
import argparse
import json
import logging
import os
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from agentguard.approval import deny_all, webhook_approver
from agentguard.guard import Guard, load_policy

logger = logging.getLogger("agentguard.proxy")


@dataclass
class ProxyConfig:
    policy: dict
    user_request: str = ""
    user_request_file: Path | None = None
    audit_dir: str = "audit_logs"
    approver_url: str | None = None


def result_text(result: dict) -> str:
    texts = [item.get("text", "") for item in result.get("content", []) if item.get("type") == "text"]
    return "\n".join(texts) if texts else json.dumps(result)


def tool_error(request_id, message: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {"content": [{"type": "text", "text": message}], "isError": True},
    }


class GuardedProxy:
    def __init__(self, server_command: list[str], config: ProxyConfig):
        self.config = config
        self.guard_lock = threading.Lock()
        self.client_lock = threading.Lock()
        self.pending: dict = {}
        self.logs_saved = False
        self.guards = [self.new_guard(self.current_request())]
        self.server = subprocess.Popen(
            server_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1
        )

    def new_guard(self, user_request: str) -> Guard:
        approver = webhook_approver(self.config.approver_url) if self.config.approver_url else deny_all
        return Guard(user_request=user_request, policy=self.config.policy, approver=approver)

    def current_request(self) -> str:
        request_file = self.config.user_request_file
        if request_file and request_file.exists():
            return request_file.read_text().strip()
        return self.config.user_request

    def guard_for_current_request(self) -> Guard:
        request = self.current_request()
        if request != self.guards[-1].user_request:
            self.guards.append(self.new_guard(request))
        return self.guards[-1]

    def send_to_client(self, line: str) -> None:
        with self.client_lock:
            sys.stdout.write(line if line.endswith("\n") else line + "\n")
            sys.stdout.flush()

    def send_to_server(self, line: str) -> None:
        try:
            self.server.stdin.write(line if line.endswith("\n") else line + "\n")
            self.server.stdin.flush()
        except BrokenPipeError:
            logger.error("MCP server is no longer accepting input")

    def handle_client_line(self, line: str) -> None:
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            logger.warning("Dropped a message from the client that is not valid JSON")
            return
        if isinstance(message, list):
            self.reject_batch(message)
            return
        if message.get("method") == "tools/call" and "id" in message and not self.allow_tool_call(message):
            return
        self.send_to_server(line)

    def allow_tool_call(self, message: dict) -> bool:
        params = message.get("params") or {}
        with self.guard_lock:
            guard = self.guard_for_current_request()
            trace, verdict = guard.check(str(params.get("name", "")), params.get("arguments") or {})
            if verdict.allowed:
                self.pending[message["id"]] = (guard, trace, verdict)
                return True
            refusal = guard.record(trace, verdict, None)
        self.send_to_client(json.dumps(tool_error(message["id"], refusal)))
        return False

    def reject_batch(self, batch: list) -> None:
        for request in batch:
            if isinstance(request, dict) and "id" in request:
                error = {"code": -32600, "message": "agentguard proxy does not support JSON-RPC batches"}
                self.send_to_client(json.dumps({"jsonrpc": "2.0", "id": request["id"], "error": error}))

    def handle_server_line(self, line: str) -> None:
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            self.send_to_client(line)
            return
        if isinstance(message, dict) and ("result" in message or "error" in message):
            self.record_result(message)
        self.send_to_client(line)

    def record_result(self, response: dict) -> None:
        with self.guard_lock:
            pending = self.pending.pop(response.get("id"), None)
            if not pending:
                return
            guard, trace, verdict = pending
            output = result_text(response["result"]) if "result" in response else json.dumps(response["error"])
            guard.record(trace, verdict, output)

    def pump_server(self) -> None:
        for line in self.server.stdout:
            if line.strip():
                self.handle_server_line(line)
        logger.info("MCP server exited with code %s", self.server.wait())
        self.save_audit_logs()
        os._exit(self.server.returncode)

    def save_audit_logs(self) -> None:
        with self.guard_lock:
            if self.logs_saved:
                return
            self.logs_saved = True
            for guard in self.guards:
                if not guard.events:
                    continue
                try:
                    guard.save_audit_log(self.config.audit_dir)
                except RuntimeError as e:
                    logger.error("Audit log not saved: %s", e)

    def run(self) -> None:
        threading.Thread(target=self.pump_server, daemon=True).start()
        for line in sys.stdin:
            if line.strip():
                self.handle_client_line(line)
        self.server.stdin.close()
        self.save_audit_logs()
        try:
            self.server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.server.terminate()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="agentguard proxy", description="Guard every tool call to an MCP server.")
    parser.add_argument("--policy", help="policy TOML file (default: the built-in policy)")
    parser.add_argument("--user-request", default="", help="the task the agent is working on")
    parser.add_argument("--user-request-file", type=Path, help="file holding the current task, re-read on every call")
    parser.add_argument("--audit-dir", default="audit_logs")
    parser.add_argument("--approver-url", help="webhook that approves `ask` calls (default: reject them)")
    parser.add_argument("server_command", nargs=argparse.REMAINDER, help="-- followed by the MCP server command")
    args = parser.parse_args(argv)

    command = args.server_command[1:] if args.server_command[:1] == ["--"] else args.server_command
    if not command:
        parser.error("give the MCP server command after --")

    load_dotenv()
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="[%(name)s] %(message)s")
    config = ProxyConfig(
        load_policy(args.policy), args.user_request, args.user_request_file, args.audit_dir, args.approver_url
    )
    GuardedProxy(command, config).run()


if __name__ == "__main__":
    main()
