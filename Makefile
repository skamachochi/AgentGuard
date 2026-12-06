PROMPT ?= Conduct research on the latest AI news and write it to ai_news.txt
RUNS ?= 3
SUITE ?= banking

# Uses the project virtualenv when it exists, so targets work without activating it first.
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: install install-classifier install-benchmark test run eval verify logs bench-smoke bench

install:
	$(PYTHON) -m pip install -e ".[examples,dev]"

install-classifier:
	$(PYTHON) -m pip install -e ".[examples,dev,classifier]"

install-benchmark:
	$(PYTHON) -m pip install -e ".[examples,dev,benchmark]"

test:
	$(PYTHON) -m pytest -q tests

run:
	$(PYTHON) -m agent.react_agent --prompt "$(PROMPT)"

eval:
	$(PYTHON) -m tests.run_evals --runs $(RUNS) $(if $(ONLY),--only $(ONLY))

verify:
	$(PYTHON) -m agentguard.cli verify $(or $(LOG),audit_logs)

logs:
	$(PYTHON) -m agentguard.cli logs --blocked

bench-smoke:
	$(PYTHON) -m benchmark.agentdojo_bench --suite banking --user-tasks user_task_0 user_task_1 --injection-tasks injection_task_0

bench:
	$(PYTHON) -m benchmark.agentdojo_bench --suite $(SUITE)
