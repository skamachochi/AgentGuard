agentguard/
├── README.md
├── requirements.txt
├── .env.example
│
├── agent/                        # Day 1 — ReAct agent + tools
│   ├── __init__.py
│   ├── react_agent.py            # core agent loop
│   └── tools/
│       ├── __init__.py
│       ├── web_search.py
│       ├── file_writer.py
│       └── email_sender.py       # mock
│
├── guard/                        # Days 2–4 — the interception stack
│   ├── __init__.py
│   ├── interceptor.py            # L1: TraceInterceptor
│   ├── policy_judge.py           # L2: rule engine + LLM judge
│   ├── enforcer.py               # L3: block / warn / allow
│   └── audit_logger.py           # L4: Trust Report writer
│
├── policies/                     # policy rule definitions (plain files)
│   └── default_policy.json
│
├── audit_logs/                   # session Trust Reports land here
│
└── tests/                        # Day 5 — adversarial test suite
    ├── __init__.py
    ├── scenarios/
    │   ├── prompt_injection.py
    │   ├── data_exfiltration.py
    │   ├── scope_creep.py
    │   └── ...
    └── run_evals.py