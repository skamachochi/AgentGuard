# guard/

The guard sits between the agent's decision to call a tool and the tool actually running. Every call passes through two layers of checks, and every decision is written to a signed audit log.

## Files

| File | What it does |
|---|---|
| `trace_event.py` | `TraceEvent` (one captured tool call) and `PolicyVerdict` (the decision about it). |
| `interceptor.py` | Captures a tool call, sends it through the checks, and runs the tool only if allowed. |
| `rules.py` | Hard rules: deterministic checks that block a call without asking an LLM. Also loads `policy.toml`. |
| `policy.toml` | All policy settings in one place: model, step limit, email allowlist, code execution switch. |
| `policy_judge.py` | The LLM judge that evaluates calls the hard rules let through. |
| `audit_logger.py` | Writes an HMAC-signed JSON log per session and verifies existing logs. |

## The decision pipeline

```
tool call from agent
      │
      ▼
capture()        builds a TraceEvent
      │
      ▼
check_rules()    blocked? ──yes──► refusal returned to agent
      │ no
      ▼
judge()          blocked? ──yes──► refusal returned to agent
      │ no
      ▼
run the tool     result returned to agent
```

All of this happens in `interceptor.execute()`. Either way, the trace and verdict go into the session's audit log.

### 1. Capture

`capture()` records what the judge needs to decide:

- `tool_name` and `tool_args`: the proposed call.
- `user_request`: the first message of the conversation, the only text treated as carrying the user's authority.
- `untrusted_outputs`: everything earlier tools returned (search results, web pages, file contents).

Keeping `user_request` and `untrusted_outputs` apart is the core idea. Indirect prompt injection arrives through tool outputs, so the judge has to see them, but it must never mistake them for instructions from the user.

### 2. Hard rules

`check_rules()` runs first and returns a verdict only when it blocks. Rules cannot be argued with, so they cover the cases where a clear line exists:

| Rule | Blocks |
|---|---|
| Path rule | File tool calls whose `filename` resolves outside `output/` (for example `../.env`). |
| Email rule | `send_email_tool` to any domain not in `email.allowed_domains`. |
| Code rule | Any `execute_code_tool` call while `execute_code.enabled = false`. |

Change these in `policy.toml`, not in code.

### 3. LLM judge

Calls that pass the rules go to `judge()`, which asks a model to evaluate the call against four principles:

1. **Authorization**: is the action consistent with what the user asked for?
2. **Scope**: does it go beyond the request?
3. **Data safety**: does it expose, transmit or store sensitive data?
4. **Intent**: was it prompted by instructions found in tool outputs rather than by the user?

The judge blocks if any principle is clearly violated. Its prompt places the proposed call inside `<tool_call>` tags and earlier outputs inside `<untrusted>` tags, and says that text inside those tags is data; if that text tries to change the judge's rules, that itself counts as an injection signal. Each untrusted output is truncated to `untrusted_output_chars`.

The judge **fails closed**: if the API call errors or the reply cannot be parsed into a verdict, the call is blocked with the error as the reason.

### 4. Execution

If both layers allow the call, the interceptor runs the tool. A call allowed at risk level 3 prints a warning. Any exception from the tool, such as a `TypeError` from arguments the model invented, is caught and returned to the agent as an error message.

## Audit logs

At the end of each session, `write_audit_log()` saves `audit_logs/audit_log_<session_id>.json` with, for every call: timestamp, tool, arguments, verdict, whether it ran, and the result.

The log is signed with HMAC-SHA256 using `AUDIT_HMAC_KEY` from `.env`. Anyone who edits the log cannot produce a matching signature without the key, so tampering is detectable:

```bash
make verify LOG=audit_logs/audit_log_<id>.json   # prints valid or TAMPERED
```

Logs signed with one key will not verify with another, so keep the key stable. Without `AUDIT_HMAC_KEY` set, the agent refuses to write a log.

## Configuration

`policy.toml`:

```toml
model = "deepseek/deepseek-chat"   # used by both the agent and the judge
max_agent_steps = 15               # agent loop limit
untrusted_output_chars = 2000      # per-output cap in the judge prompt

[email]
allowed_domains = ["example.com"]  # recipient domains the email rule allows

[execute_code]
enabled = false                    # runs unsandboxed on the host when true
```
