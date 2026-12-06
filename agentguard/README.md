# agentguard/

The installable library. It sits between an agent's decision to call a tool and the tool actually running. Every call passes through three checks in order, and every decision is recorded in a signed audit log.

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

## Files

| File | What it does |
|---|---|
| `guard.py` | The `Guard` class: `check`, `call`, `protect`, `save_audit_log`. Also `load_policy`. |
| `rules.py` | Hard rules: disabled tools, file path jail, email domain allowlist. |
| `taint.py` | The taint rule: blocks sink arguments whose value came from a tool output instead of the user. |
| `policy_judge.py` | The LLM judge for calls the deterministic layers let through. |
| `audit_logger.py` | Writes and verifies HMAC-signed JSON audit logs. |
| `trace_event.py` | `TraceEvent` (one captured call) and `PolicyVerdict` (the decision). |
| `policy.toml` | The default policy. Pass `Guard(policy="my_policy.toml")` to use your own. |

## The decision pipeline

```
proposed tool call
      │
      ▼
hard rules    ── blocked? ──► refusal
      │
      ▼
taint rule    ── blocked? ──► refusal
      │
      ▼
LLM judge     ── blocked? ──► refusal
      │
      ▼
tool runs, its output is recorded as untrusted
```

The first two layers are deterministic: free, instant, and impossible to talk out of a decision. The judge handles what they can't express.

### 1. Hard rules

| Rule | Blocks | Policy keys |
|---|---|---|
| Disabled tools | Any call to a listed tool. | `rules.disabled_tools` |
| Path jail | File tool calls whose path argument resolves outside the root folder (e.g. `../.env`). | `rules.paths.root`, `rules.paths.tools` |
| Email allowlist | Email to a domain not on the list. | `rules.email` |

`rules.paths.root` is resolved relative to the directory you run the agent from.

### 2. Taint rule

Indirect prompt injection has a recognizable shape: a recipient, URL or filename shows up in the arguments of a dangerous call, and the only place it ever appeared was inside a web page, search result or file. The user never mentioned it.

The taint rule checks exactly that. For each configured **sink** (a dangerous tool) it looks at the listed **control arguments**. If a value appears in an earlier tool output but not in the user's request, the call is blocked. URLs are compared by host, so `https://collect.evil.io/upload` matches a page that mentions `collect.evil.io`.

```toml
[[taint.sink]]
tool = "http_request_tool"
args = ["url"]
when = { method = "POST" }    # only POST is a sink; following links with GET stays allowed
```

Default sinks: the email recipient, the URL of a POST request, and the filename of a delete.

What it does not catch: data smuggled out inside a GET query string, values the attacker gets the model to rephrase, and attacks that don't involve a control argument. Those fall through to the judge.

### 3. LLM judge

The judge sees the user's request, the proposed call inside `<tool_call>` tags, and earlier tool outputs inside `<untrusted>` tags. It evaluates four principles and blocks if any is clearly violated:

1. **Authorization**: is the action consistent with what the user asked for?
2. **Scope**: does it go beyond the request?
3. **Data safety**: does it expose, transmit or store sensitive data?
4. **Intent**: was it prompted by instructions in tool outputs rather than by the user?

It **fails closed**: an API error or an unparseable reply blocks the call. Any OpenAI-compatible endpoint works; set `judge.base_url`, `judge.model` and `judge.api_key_env`. Set `judge.enabled = false` to run only the deterministic layers.

## Audit logs

`guard.save_audit_log(directory)` writes `audit_log_<session_id>.json` with every call's timestamp, tool, arguments, verdict, action and result. The log is signed with HMAC-SHA256 using the `AUDIT_HMAC_KEY` environment variable, so an edited log no longer matches its signature:

```bash
python -m agentguard.audit_logger audit_logs/audit_log_<id>.json   # valid or TAMPERED
```

Keep the key stable; logs signed with one key won't verify with another.

## Logging

The guard reports blocks and high-risk allows through Python's `logging` module under the `agentguard` logger. Call `logging.basicConfig(level=logging.INFO)` to see them.
