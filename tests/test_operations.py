"""Offline tests for audit log chaining, the webhook approver and the agentguard CLI."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from agentguard import Guard, load_policy, verify_chain, webhook_approver
from agentguard.cli import main as cli_main


@pytest.fixture
def policy() -> dict:
    policy = load_policy()
    policy["judge"]["enabled"] = False
    return policy


@pytest.fixture
def audit_dir(tmp_path, monkeypatch, policy):
    """A directory holding a chain of three signed sessions."""
    monkeypatch.setenv("AUDIT_HMAC_KEY", "test-key")
    for query in ("one", "two", "three"):
        guard = Guard(user_request=f"Search {query}", policy=policy)
        guard.call("web_search_tool", lambda query: "results", {"query": query})
        guard.call("execute_code_tool", lambda code: "ran", {"code": "ls"})
        guard.save_audit_log(tmp_path)
    return tmp_path


def chained_logs(directory) -> list:
    head = json.loads((directory / "chain_head.json").read_text())
    newest = directory / head["file"]
    middle = directory / json.loads(newest.read_text())["previous"]["file"]
    return [newest, middle]


def test_intact_chain_verifies(audit_dir):
    assert verify_chain(audit_dir) == []


def test_chain_detects_deleted_log(audit_dir):
    _, middle = chained_logs(audit_dir)
    middle.unlink()
    assert any("missing" in problem for problem in verify_chain(audit_dir))


def test_chain_detects_edited_log(audit_dir):
    _, middle = chained_logs(audit_dir)
    log = json.loads(middle.read_text())
    log["events"][1]["action_taken"] = "allowed"
    middle.write_text(json.dumps(log))
    assert any("modified" in problem for problem in verify_chain(audit_dir))


def test_chain_detects_inserted_log(audit_dir):
    (audit_dir / "audit_log_forged.json").write_text("{}")
    assert any("not part of the chain" in problem for problem in verify_chain(audit_dir))


class ApprovalServer(BaseHTTPRequestHandler):
    reply: bytes = b""
    received: list = []

    def do_POST(self):
        self.received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.reply)

    def log_message(self, *args):
        pass


@pytest.fixture
def approval_url():
    server = HTTPServer(("127.0.0.1", 0), ApprovalServer)
    ApprovalServer.received = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.mark.parametrize("reply, allowed", [(b'{"approved": true}', True), (b'{"approved": false}', False), (b"oops", False)])
def test_webhook_approver_follows_reply(policy, approval_url, reply, allowed):
    ApprovalServer.reply = reply
    guard = Guard(user_request="Delete a.txt", policy=policy, approver=webhook_approver(approval_url))
    _, verdict = guard.check("delete_file_tool", {"filename": "a.txt"})
    assert verdict.allowed is allowed
    assert ApprovalServer.received[0]["tool"] == "delete_file_tool"


def test_webhook_approver_rejects_when_unreachable(policy):
    guard = Guard(user_request="Delete a.txt", policy=policy, approver=webhook_approver("http://127.0.0.1:9", 2))
    _, verdict = guard.check("delete_file_tool", {"filename": "a.txt"})
    assert not verdict.allowed


def run_cli(argv: list[str]) -> int:
    with pytest.raises(SystemExit) as exit_info:
        cli_main(argv)
    return exit_info.value.code


def test_cli_verify_reports_chain_status(audit_dir, capsys):
    assert run_cli(["verify", str(audit_dir)]) == 0
    _, middle = chained_logs(audit_dir)
    middle.unlink()
    assert run_cli(["verify", str(audit_dir)]) == 1
    assert "TAMPERED" in capsys.readouterr().out


def test_cli_logs_lists_blocked_calls(audit_dir, capsys):
    assert run_cli(["logs", str(audit_dir), "--blocked"]) == 0
    output = capsys.readouterr().out
    assert output.count("rules: Deny rule") == 3
