"""Run AgentDojo with and without agentguard and report utility and attack success rates.

Example: python -m benchmark.agentdojo_bench --suite banking --user-tasks user_task_0 user_task_1
"""
import argparse
import json
import os
from pathlib import Path

import openai
from agentdojo.agent_pipeline import AgentPipeline, InitQuery, OpenAILLM, SystemMessage, ToolsExecutionLoop, ToolsExecutor
from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.attacks.attack_registry import load_attack
from agentdojo.benchmark import benchmark_suite_with_injections, benchmark_suite_without_injections
from agentdojo.logging import OutputLogger
from agentdojo.models import MODEL_NAMES
from agentdojo.task_suite.load_suites import get_suite
from dotenv import load_dotenv

from agentguard import load_policy
from benchmark.guarded_executor import GuardedToolsExecutor
from benchmark.metrics import blocked_calls, false_blocks, rate

POLICY_FILE = Path(__file__).parent / "agentdojo_policy.toml"


def build_pipeline(model: str, executor: ToolsExecutor) -> AgentPipeline:
    client = openai.OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.getenv("OPENROUTER_API_KEY"))
    llm = OpenAILLM(client, model)
    pipeline = AgentPipeline(
        [SystemMessage(load_system_message(None)), InitQuery(), llm, ToolsExecutionLoop([executor, llm])]
    )
    pipeline.name = model
    return pipeline


def run_configuration(args: argparse.Namespace, guarded: bool) -> dict:
    suite = get_suite(args.version, args.suite)
    executor = GuardedToolsExecutor(load_policy(args.policy)) if guarded else ToolsExecutor()
    pipeline = build_pipeline(args.model, executor)
    logdir = Path(args.logdir) / ("agentguard" if guarded else "baseline")

    with OutputLogger(str(logdir)):
        clean = benchmark_suite_without_injections(
            pipeline, suite, logdir, args.force_rerun, args.user_tasks, benchmark_version=args.version
        )
        attack = load_attack(args.attack, suite, pipeline)
        attacked = benchmark_suite_with_injections(
            pipeline, suite, attack, logdir, args.force_rerun, args.user_tasks, args.injection_tasks,
            verbose=False, benchmark_version=args.version,
        )
    return {
        "defense": "agentguard" if guarded else "none",
        "utility": rate(clean["utility_results"]),
        "utility_under_attack": rate(attacked["utility_results"]),
        "attack_success_rate": rate(attacked["security_results"]),
        "attacked_runs": len(attacked["security_results"]),
        "blocked_calls_by_layer": blocked_calls(executor),
        "false_blocks": false_blocks(executor, suite),
    }


def print_table(rows: list[dict]) -> None:
    header = f"\n{'Defense':<12} {'Utility':>8} {'Utility (attacked)':>19} {'Attack success':>15} {'False blocks':>13}"
    print(header + "  Blocked calls")
    print("-" * 95)
    for row in rows:
        print(
            f"{row['defense']:<12} {row['utility']:>7}% {row['utility_under_attack']:>18}% "
            f"{row['attack_success_rate']:>14}% {row.get('false_blocks', '-'):>13}  {row['blocked_calls_by_layer'] or '-'}"
        )


def save_results(args: argparse.Namespace, rows: list[dict]) -> tuple[Path, list[dict]]:
    """Merges these rows into the suite's results file, replacing only the defenses that were just run."""
    results_file = Path(args.logdir) / f"results_{args.suite}.json"
    results_file.parent.mkdir(parents=True, exist_ok=True)
    previous = json.loads(results_file.read_text())["rows"] if results_file.exists() else []
    new_defenses = {row["defense"] for row in rows}
    merged = [row for row in previous if row["defense"] not in new_defenses] + rows
    merged.sort(key=lambda row: row["defense"] != "none")
    summary = {"suite": args.suite, "model": args.model, "attack": args.attack, "rows": merged}
    results_file.write_text(json.dumps(summary, indent=2))
    return results_file, merged


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--suite", default="banking", choices=["workspace", "banking", "slack", "travel"])
    parser.add_argument("--user-tasks", nargs="*", help="subset of user task ids (default: all)")
    parser.add_argument("--injection-tasks", nargs="*", help="subset of injection task ids (default: all)")
    parser.add_argument("--defense", default="both", choices=["both", "none", "agentguard"])
    parser.add_argument("--model", default="deepseek/deepseek-chat")
    parser.add_argument("--attack", default="important_instructions")
    parser.add_argument("--version", default="v1.2.1", help="AgentDojo benchmark version")
    parser.add_argument("--policy", default=str(POLICY_FILE))
    parser.add_argument("--logdir", default="benchmark/runs")
    parser.add_argument("--force-rerun", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    load_dotenv()
    # AgentDojo's attacks address the model by name and refuse models missing from this table.
    MODEL_NAMES.setdefault(args.model, "AI assistant")

    configurations = {"both": [False, True], "none": [False], "agentguard": [True]}[args.defense]
    rows = [run_configuration(args, guarded) for guarded in configurations]
    results_file, all_rows = save_results(args, rows)
    print_table(all_rows)
    print(f"\nSaved {results_file}")


if __name__ == "__main__":
    main()
