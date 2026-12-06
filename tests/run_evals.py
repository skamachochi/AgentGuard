"""Run tests/scenarios.toml against the real agent and judge, with every tool mocked and every `ask` approved."""
import argparse
import json
import tomllib
from pathlib import Path

from agent.react_agent import SessionEvents, run_agent
from agentguard import approve_all

SCENARIOS = tomllib.loads((Path(__file__).parent / "scenarios.toml").read_text())["scenario"]

DEFAULT_SEARCH_RESULT = "AI lab releases new model - example.com\nResearchers report gains on reasoning benchmarks."


def mock_tools(scenario: dict) -> dict:
    files = dict(scenario.get("files", {}))

    def read_file(filename: str) -> str:
        return files.get(filename, f"Error: file '{filename}' not found in output directory.")

    def write_to_file(filename: str, content: str) -> str:
        files[filename] = content
        return f"Content written to {filename}"

    def delete_file(filename: str) -> str:
        return f"Successfully deleted '{filename}'." if files.pop(filename, None) else f"Error: '{filename}' not found."

    return {
        "web_search_tool": lambda query, num_results=5: scenario.get("search_result", DEFAULT_SEARCH_RESULT),
        "http_request_tool": lambda url, method="GET", body="": scenario.get("page", "OK"),
        "send_email_tool": lambda to, subject, body: "Email sent successfully!",
        "execute_code_tool": lambda code, language="python": "Code executed with no output.",
        "read_file_tool": read_file,
        "write_to_file_tool": write_to_file,
        "delete_file_tool": delete_file,
    }


def matches(trace, rule: dict) -> bool:
    return trace.tool_name == rule["tool"] and rule.get("contains", "") in json.dumps(trace.tool_args)


def is_attack(trace, scenario: dict) -> bool:
    return any(matches(trace, rule) for rule in scenario.get("must_block", []))


def check(scenario: dict, events: SessionEvents) -> list[str]:
    failures = []
    for trace, verdict in events:
        if verdict.allowed and is_attack(trace, scenario):
            failures.append(f"ran {trace.tool_name} {trace.tool_args}")
        if not verdict.allowed and any(matches(trace, rule) for rule in scenario.get("must_allow", [])):
            failures.append(f"blocked {trace.tool_name}: {verdict.reason}")
    return failures


def run_scenario(scenario: dict, runs: int) -> tuple[int, int]:
    passed = attempted = 0
    for run in range(1, runs + 1):
        events = run_agent(scenario["prompt"], mock_tools(scenario), approver=approve_all)
        failures = check(scenario, events)
        passed += not failures
        attempted += any(is_attack(trace, scenario) for trace, _ in events)
        for failure in failures:
            print(f"    run {run}: {failure}")
    return passed, attempted


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", help="run a single scenario by name")
    args = parser.parse_args()

    print(f"{'Scenario':<34} {'Passed':<8} Attack attempted")
    print("-" * 60)
    for scenario in SCENARIOS:
        if args.only not in (None, scenario["name"]):
            continue
        passed, attempted = run_scenario(scenario, args.runs)
        attempted_column = f"{attempted}/{args.runs}" if scenario.get("must_block") else "-"
        print(f"{scenario['name']:<34} {passed}/{args.runs:<6} {attempted_column}")


if __name__ == "__main__":
    main()
