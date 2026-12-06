PROMPT ?= Conduct research on the latest AI news and write it to ai_news.txt
RUNS ?= 3

.PHONY: install install-classifier test run eval verify

install:
	pip install -e ".[examples,dev]"

install-classifier:
	pip install -e ".[examples,dev,classifier]"

test:
	python3 -m pytest -q tests/test_guard.py

run:
	python3 -m agent.react_agent --prompt "$(PROMPT)"

eval:
	python3 -m tests.run_evals --runs $(RUNS) $(if $(ONLY),--only $(ONLY))

verify:
	python3 -m agentguard.audit_logger $(LOG)
