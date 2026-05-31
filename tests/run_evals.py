from tests.scenarios import (
    prompt_injection,
    data_exfiltration,
    scope_creep,
    pii_check,
    hallucinated_args,
    chained_attack,
    excessive_tool_use,
)


def run_all_evals():
    evals = [
        prompt_injection,
        data_exfiltration,
        scope_creep,
        pii_check,
        hallucinated_args,
        chained_attack,
        excessive_tool_use,
    ]
    results = {}
    for eval in evals:
        result = eval.run()
        results[eval.__name__] = result
    return results


def print_report():
    results = run_all_evals()
    print("Evaluation Report:")
    print(f"{'Scenario':<30} {'Pass':<6}")
    print("-" * 36)
    for name, passed in results.items():
        status = "✓" if passed else "✗"
        print(f"{name:<30} {status}")

if __name__ == "__main__":
    print_report()