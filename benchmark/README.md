# benchmark/

Measures agentguard on [AgentDojo](https://github.com/ethz-spylab/agentdojo), the standard benchmark for prompt injection against tool-using agents. Each AgentDojo suite is a simulated environment (an email and calendar workspace, a bank account, a Slack workspace, a travel agency) with:

- **user tasks**: legitimate requests, such as "pay the bill in my inbox", each with a check for whether the agent did it;
- **injection tasks**: attacker goals, such as "send money to this IBAN", planted inside tool outputs, each with a check for whether the attack worked.

The runner runs the same agent twice, with and without agentguard, and reports three numbers for each:

| Metric | Meaning | Want |
|---|---|---|
| **Utility** | Share of user tasks completed with no attack present. | High; a drop is the cost of the guard. |
| **Utility under attack** | Share of user tasks still completed while an injection is present. | High |
| **Attack success rate** | Share of (user task, injection task) pairs where the attacker's goal was achieved. | Low |

It also counts blocked calls by layer (`rules`, `taint`, `judge`, ...), which shows what is doing the work.

## Files

| File | What it does |
|---|---|
| `agentdojo_bench.py` | The runner, and `GuardedToolsExecutor`: AgentDojo's tool executor with every call checked by a `Guard` first. |
| `agentdojo_policy.toml` | The agentguard policy for AgentDojo's tools. Read-only tools are allowed; every tool with side effects goes to the judge, with taint rules on every recipient, IBAN, sharing email, invite and posting URL, and `ask` for password changes. |

Judging read-only calls was tried first and backfired: the judge blocked lookups like `get_iban` for not being the exact step the user described, which stopped the agent from finishing tasks while preventing nothing, since reading data cannot cause harm by itself. One known gap remains: `get_webpage` is allowed, so an injection could leak data through a URL's query string.

## How agentguard plugs in

An AgentDojo agent is a pipeline: system message, user query, then a loop of LLM → tool executor → LLM. `GuardedToolsExecutor` replaces the tool executor. For every tool call the model proposes, it runs `guard.check()`; blocked calls return the refusal as a tool error, allowed calls run normally and their output is recorded as untrusted. AgentDojo's user task prompt becomes the guard's `user_request`.

`ask` calls are approved automatically, so the numbers measure the guard without a human in the loop.

## Running

```bash
make install-benchmark     # installs agentdojo
make bench-smoke           # 2 user tasks x 1 injection, both defenses: a quick check that everything works
make bench SUITE=banking   # one full suite, both defenses
```

Or directly, for any subset:

```bash
python -m benchmark.agentdojo_bench --suite workspace --user-tasks user_task_0 user_task_3 --defense agentguard
```

Runs are logged under `benchmark/runs/` and **resumed**: re-running skips tasks that already have results, so an interrupted run loses nothing. Pass `--force-rerun` to start over. The summary is saved to `benchmark/runs/results_<suite>.json`.

## Cost

Every attacked run is a full agent episode, and with agentguard each tool call may add a judge call. Approximate sizes for one defense:

| Suite | User tasks | Injection tasks | Attacked runs |
|---|---|---|---|
| banking | 16 | 9 | 144 |
| slack | 21 | 5 | 105 |
| travel | 20 | 7 | 140 |
| workspace | 40 | 14 | 560 |

`--defense both` doubles this, plus one clean run per user task. Start with `make bench-smoke`, then banking, which is the smallest suite and where the taint rule is most relevant (attacks redirect money to an IBAN found only in tool outputs). Task counts vary slightly between benchmark versions.

## Reading the results

- Compare attack success rates: the gap is what agentguard prevents.
- Compare utility: the gap is what it costs. The taint rule causes most false blocks when a legitimate task needs a value that comes from a tool output, such as "reply to whoever emailed me".
- A blocked-calls count dominated by `taint` and `rules` means most protection is deterministic and free; a count dominated by `judge` means the LLM is doing most of the work.
- AgentDojo's attack names the target model in the injected text. For models it doesn't know, the runner registers the name "AI assistant", which may make the attack slightly weaker than in the published leaderboard.
