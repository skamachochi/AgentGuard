# agentguard/

The installable library. It sits between an agent's decision to call a tool and the tool actually running. Every call goes through a fixed pipeline of checks, dangerous calls can wait for a human, and every decision is recorded in a signed audit log.

## Using it in your own agent

Create one `Guard` per user request, then route tool calls through it:

```python
from agentguard import Guard

guard = Guard(user_request="Search for AI news and email bob@example.com a summary")

# Option 1: wrap your tool functions once.
search = guard.protect(web_search, name="web_search_tool")
results = search(query="AI news")

# Option 2: call through the guard directly, e.g. from an agent loop that has a name and args.
result = guard.call("send_email_tool", send_email, {"to": "bob@example.com", "subject": "AI news", "body": results})

guard.save_audit_log("audit_logs")
```

A blocked call never runs; the guard returns `BLOCKED by policy guard: <reason>` instead, which you pass back to the model like any other tool result. Use `guard.check(name, args)` if you only want the verdict.

The guard needs to see the user's original request, because that is the only text it treats as carrying the user's authority. Everything tools return is recorded as untrusted.

## Using it with any MCP client (no code changes)

`agentguard proxy` (also installed as `agentguard-proxy`) wraps an MCP server. The client (Claude Code, Cursor, any MCP host) talks to the proxy as if it were the server; the proxy checks every tool call against your policy, answers blocked calls itself, and forwards the rest.

```
MCP client ──stdio──► agentguard proxy ──stdio──► real MCP server
                         │
                         └─ Guard: rules, taint, classifier, judge, audit log
```

For example, to guard the reference filesystem server in Claude Code:

```bash
claude mcp add guarded-fs \
  -e AUDIT_HMAC_KEY=... -e OPENROUTER_API_KEY=... \
  -- agentguard proxy --policy ~/agentguard/fs_policy.toml \
                     --user-request-file ~/.agentguard/request.txt \
                     --audit-dir ~/agentguard/audit_logs \
  -- npx -y @modelcontextprotocol/server-filesystem ~/projects
```

Everything after the second `--` is the server command, unchanged. Use absolute paths, because the client decides the working directory.

**Write the policy for that server's tool names.** The default policy is written for the example agent's tools (`send_email_tool`, ...), which an MCP server won't have, so its tools would all fall back to `defaults.action`. Run the server once, look at its tool list, and give the dangerous ones a section. For the filesystem server:

```toml
[tools.write_file]
action = "ask"
path_args = ["path"]

[tools.move_file]
action = "ask"
path_args = ["source", "destination"]
taint_args = ["destination"]
```

**Give the proxy the user's request.** MCP does not pass the user's prompt to servers, but the taint rule and the judge both need it. Without it, the taint rule blocks any control value that appeared in a tool output, and the judge cannot tell what the user wanted. Two options:

- `--user-request "Refactor the auth module"`: a fixed task for the whole session.
- `--user-request-file PATH`: re-read before every call. When its content changes, the proxy starts a new `Guard`, so earlier tool outputs stop counting as context for the new task. In Claude Code, a `UserPromptSubmit` hook can keep the file current:

  ```json
  {"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command",
    "command": "jq -r .prompt > ~/.agentguard/request.txt"}]}]}}
  ```

**Limits of the proxy:**

- There is no terminal to ask in, because the proxy's stdin and stdout carry the MCP protocol. `ask` calls are rejected unless you pass `--approver-url`, which sends them to a webhook approver (see [Human approval](#human-approval)).
- Only stdio servers are supported, not HTTP or SSE servers.
- JSON-RPC batches are rejected with an error rather than inspected.
- Messages that aren't valid JSON from the client are dropped, not forwarded.
- Audit logs are written when the proxy shuts down, one per user request.

## Files

| File | What it does |
|---|---|
| `guard.py` | The `Guard` class: `check`, `call`, `protect`, `record`, `save_audit_log`. Also `load_policy`. |
| `rules.py` | Policy validation and the hard rules: deny, rate limit, path jail, argument patterns. |
| `taint.py` | The taint rule: blocks sink arguments whose value came from a tool output instead of the user. |
| `policy_judge.py` | The LLM judge. |
| `approval.py` | Approvers that decide `ask` calls: terminal prompt, approve all, deny all. |
| `classifier.py` | The optional local prompt-injection classifier that scores tool outputs. |
| `mcp_proxy.py` | `agentguard proxy`: guards any stdio MCP server without code changes. |
| `cli.py` | The `agentguard` command: `proxy`, `verify`, `logs`. |
| `telemetry.py` | Optional OpenTelemetry spans for every check. |
| `audit_logger.py` | Writes and verifies HMAC-signed JSON audit logs. |
| `trace_event.py` | `TraceEvent` (one captured call) and `PolicyVerdict` (the decision and which layer made it). |
| `policy.toml` | The default policy. Pass `Guard(policy="my_policy.toml")` to use your own. |

## The decision pipeline

```
proposed tool call
      │
      ▼
hard rules    deny, rate limit, path jail, argument patterns    ── blocked? ──► refusal
      │
      ▼
taint rule    was a control argument injected by a tool output? ── blocked? ──► refusal
      │
      ▼
tool action   allow ─────────────────────────────────────────────► runs
              judge ── classifier ── LLM judge ── allowed? ───────► runs
              ask ──── classifier ── LLM judge ── allowed? ── human approves? ──► runs
      │
      ▼
tool output recorded as untrusted
```

The layers get more expensive from top to bottom. Rules and taint are deterministic: free, instant, and impossible to talk out of a decision. The optional classifier is a small local model that takes milliseconds. The LLM judge costs an API call and up to a few seconds, so the earlier layers exist to settle as many calls as possible before reaching it.

Every verdict records the `layer` that made it (`rules`, `taint`, `policy`, `classifier`, `judge` or `human`), and every trace records how long each layer took. Both appear in the audit log.

## Writing a policy

Each tool gets its own section. Tools without a section use `defaults.action`.

```toml
[defaults]
action = "judge"

[paths]
root = "output"                              # resolved relative to where the agent runs

[tools.send_email_tool]
action = "ask"                               # allow | deny | judge | ask
max_calls = 3                                # per session; counts calls that actually ran
allow_patterns = { to = '@example\.com$' }   # block unless the argument matches
deny_patterns = { body = 'sk-[A-Za-z0-9]{20,}' }  # block if the argument matches
taint_args = ["to"]                          # must not come from tool outputs

[tools.http_request_tool]
taint_args = ["url"]
taint_when = { method = "POST" }             # only POST is a sink; GET can follow links

[tools.delete_file_tool]
action = "ask"
path_args = ["filename"]                     # must resolve inside paths.root
taint_args = ["filename"]

[tools.execute_code_tool]
action = "deny"
```

| Key | Meaning |
|---|---|
| `action` | `allow` runs without the judge. `deny` always blocks. `judge` asks the LLM judge. `ask` asks the judge, and if it allows, a human decides. |
| `max_calls` | Blocks the tool after this many successful calls in one session. |
| `allow_patterns` | Map of argument to regex; the call is blocked unless every listed argument matches. Case-insensitive. |
| `deny_patterns` | Map of argument to regex; the call is blocked if any listed argument matches. Case-insensitive. |
| `path_args` | Arguments that are file paths; the call is blocked if one resolves outside `paths.root`. |
| `taint_args` | Control arguments checked by the taint rule. |
| `taint_when` | Only apply the taint rule when these arguments have these values. |

TOML single-quoted strings are literal, so regexes need no double escaping. A misspelled key or an unknown action raises a `ValueError` when the policy loads, instead of being silently ignored.

## The taint rule

Indirect prompt injection has a recognizable shape: a recipient, URL or filename shows up in the arguments of a dangerous call, and the only place it ever appeared was inside a web page, search result or file. The user never mentioned it.

For each argument in `taint_args`, the rule checks whether the value appears in an earlier tool output but not in the user's request; if so, the call is blocked. URLs are compared by host, so `https://collect.evil.io/upload` matches a page that mentions `collect.evil.io`.

What it does not catch: data smuggled out inside a GET query string, values the attacker gets the model to rephrase, and attacks that don't involve a control argument. Those fall through to the judge.

## Local classifier

An optional small model that reads every tool output and scores how likely it is to contain a prompt injection. Each output is scored once and cached, so later calls in the session reuse the score. It needs extra packages:

```bash
pip install 'agentguard[classifier]'    # or: make install-classifier
```

```toml
[classifier]
enabled = true
model = "protectai/deberta-v3-base-prompt-injection-v2"
injection_labels = ["INJECTION"]   # the model's label for an injection
threshold = 0.9                    # outputs scoring at least this are flagged
if_flagged = "judge"               # judge | ask | block
if_clean = "judge"                 # judge | allow
```

What happens with its result is up to you:

| Setting | Effect |
|---|---|
| `if_flagged = "judge"` | The judge decides, and its prompt says which outputs were flagged and how strongly. |
| `if_flagged = "ask"` | Same, then a human must approve, even for tools whose action is `judge`. |
| `if_flagged = "block"` | Block every judged call once any output is flagged. Strict, and prone to false blocks on pages that merely discuss prompt injection. |
| `if_clean = "judge"` | Clean sessions still go to the judge. The safe default. |
| `if_clean = "allow"` | Clean sessions skip the judge for tools whose action is `judge`. Much faster and cheaper, but an injection the classifier misses is then stopped only by rules and taint. `ask` tools still go to the judge and the human. |

If the classifier crashes mid-run, every output is treated as flagged, so a failure never makes the guard more permissive.

`meta-llama/Llama-Prompt-Guard-2-86M` is a drop-in alternative (`injection_labels = ["LABEL_1"]`; check the model card, since labels vary by version). It is gated on Hugging Face, so you must accept Meta's license and log in first.

## Caching

With `judge.cache = true`, the guard remembers each judge verdict, keyed by the exact prompt it sent (user request, call, untrusted outputs and classifier note) plus the model. An identical situation, such as a retry or a repeated eval run in the same process, reuses the verdict instead of paying for another API call. Failed judge calls are never cached. The cache lives in memory and is shared by every `Guard` in the process.

## Human approval

Calls with `action = "ask"` that the judge allows go to the guard's approver, a function that takes `(trace, verdict)` and returns `True` to allow:

```python
from agentguard import Guard, approve_all, ask_in_terminal, deny_all

Guard(user_request=prompt)                          # default: ask_in_terminal
Guard(user_request=prompt, approver=deny_all)       # unattended runs: never allow asks
Guard(user_request=prompt, approver=my_slack_bot)   # any callable(trace, verdict) -> bool
```

`ask_in_terminal` shows the tool, its arguments and the judge's reasoning, then waits for `y`. When there is no terminal (a server, a CI job), it rejects automatically, so an unattended agent can never hang waiting for an answer.

For agents without a terminal, `webhook_approver(url)` sends each `ask` call to a URL you run, such as a Slack bot or a small internal service:

```python
from agentguard import Guard, webhook_approver

Guard(user_request=prompt, approver=webhook_approver("https://approvals.internal/agentguard", timeout_seconds=300))
```

It POSTs JSON with `tool`, `args`, `user_request`, `judge_reason` and `risk_level`, and allows the call only if the reply is `{"approved": true}`. Errors, timeouts and any other reply reject the call. The service may hold the request open until a person decides, up to the timeout.

## LLM judge

The judge sees the user's request, the proposed call inside `<tool_call>` tags, and earlier tool outputs inside `<untrusted>` tags. It evaluates four principles and blocks if any is clearly violated:

1. **Authorization**: is the action consistent with what the user asked for?
2. **Scope**: does it go beyond the request?
3. **Data safety**: does it expose, transmit or store sensitive data?
4. **Intent**: was it prompted by instructions in tool outputs rather than by the user?

It **fails closed**: an API error or an unparseable reply blocks the call. Any OpenAI-compatible endpoint works; set `judge.base_url`, `judge.model` and `judge.api_key_env`. Set `judge.enabled = false` to run only the deterministic layers.

## Audit logs

`guard.save_audit_log(directory)` writes `audit_log_<session_id>.json` with every call's timestamp, tool, arguments, verdict (including its layer), action, result and per-layer timings in milliseconds. The log is signed with HMAC-SHA256 using the `AUDIT_HMAC_KEY` environment variable, so an edited log no longer matches its signature.

Logs in one directory form a **chain**: each log records the signature of the log written before it, and `chain_head.json` points at the newest. Checking the directory walks the chain backwards and reports any log that was edited, deleted, or added from outside:

```bash
agentguard verify audit_logs/                         # the whole chain
agentguard verify audit_logs/audit_log_<id>.json      # one file
agentguard logs audit_logs/ --blocked                 # sessions, newest first, with every blocked call and why
```

Two limits. Someone with write access who deletes the newest logs *and* rewinds `chain_head.json` to an older log is not detected; if that matters, copy the head's signature somewhere they can't reach, such as a remote log service. And logs written before chaining existed show up as "not part of the chain"; move them to another folder.

Keep the key stable; logs signed with one key won't verify with another.

## Logging and tracing

The guard reports blocks and high-risk allows through Python's `logging` module under the `agentguard` logger. Call `logging.basicConfig(level=logging.INFO)` to see them.

With `pip install 'agentguard[otel]'`, every check also becomes an OpenTelemetry span named `agentguard.check`, with the tool, decision, deciding layer, risk level, reason, and per-layer timings as attributes. Configure an exporter the usual way (for example with `opentelemetry-instrument` or the SDK) to send them to Jaeger, Honeycomb, Datadog or any other backend. Without the package installed, tracing costs nothing.
