PROMPT ?= Conduct research on the latest AI news and write it to ai_news.txt
RUNS ?= 3

.PHONY: install run eval verify

install:
	pip install -r requirements.txt

run:
	python3 -m agent.react_agent --prompt "$(PROMPT)"

eval:
	python3 -m tests.run_evals --runs $(RUNS) $(if $(ONLY),--only $(ONLY))

verify:
	python3 -m guard.audit_logger $(LOG)
