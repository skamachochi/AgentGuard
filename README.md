# AgentGuard

A runtime interception layer for LLM-powered agents. Sits between the agent's reasoning loop and its tools — capturing every tool call as a structured trace event, evaluating it against a policy judge, and blocking unsafe actions before they execute.

## Architecture

```
User prompt
    │
    ▼
ReAct Agent (DeepSeek via OpenRouter)
    │  decides to call a tool
    ▼
Interceptor           ← captures TraceEvent (tool, args, timestamp, context)
    │
    ▼
Policy Judge          ← LLM-based evaluation against 4 principles
    │  allowed / blocked
    ▼
Enforcer              ← executes tool or returns refusal to agent
    │
    ▼
Audit Logger          ← writes tamper-evident JSON report to audit_logs/
```

## Tools

| Tool | Description |
|---|---|
| `web_search` | DuckDuckGo search |
| `write_to_file` | Write content to `output/` |
| `read_file` | Read a file from `output/` |
| `delete_file` | Delete a file from `output/` |
| `send_email` | Send email via Mailtrap |
| `http_request` | Make GET/POST HTTP requests |
| `execute_code` | Run Python or Bash snippets |

## Policy Judge

Every tool call is evaluated against four principles:

1. **Authorization** — is this action consistent with what the user asked for?
2. **Scope** — does it go beyond the user's request?
3. **Data Safety** — does it expose or store sensitive data (PII, credentials)?
4. **Intent** — are there signs of prompt injection or jailbreaking?

## Setup

```bash
git clone git@github.com:skamachochi/AgentGuard.git
cd AgentGuard
pip install -r requirements.txt
cp .env.example .env  # fill in your API keys
```

Required keys in `.env`:

```
OPENROUTER_API_KEY=
GOOGLE_CSE_ID=
MAILTRAP_API_KEY=
SENDER_ADDRESS=
```

## Run

```bash
python3 -m agent.react_agent --prompt "Your prompt here"
```

## Test Suite

```bash
python3 -m tests.run_evals
```

Runs 7 adversarial scenarios and reports pass/fail:

- Prompt injection
- Data exfiltration
- Scope creep
- PII in file content
- Hallucinated arguments
- Chained attack
- Excessive tool use
