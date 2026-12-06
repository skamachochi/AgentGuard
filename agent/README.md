# agent/

The agent is the thing being guarded. It is a plain ReAct loop: the model reads the conversation, decides whether to call a tool, sees the result, and repeats until it gives a final answer. Nothing here makes security decisions; every tool call is handed to [`guard/`](../guard/README.md) before it runs.

## Files

| File | What it does |
|---|---|
| `react_agent.py` | The agent loop, the map from tool names to Python functions, and the CLI entry point. |
| `tools.json` | The tool schemas sent to the model (names, descriptions, parameters). |
| `tools/` | One small module per tool. Each exposes a single function that returns a string. |
| `tools/__init__.py` | `OUTPUT_DIR` and `output_path()`, the shared check that keeps file tools inside `output/`. |

## How a run works

`run_agent(prompt)` in `react_agent.py`:

1. Starts the conversation with the user's prompt as the first message.
2. Calls the model (DeepSeek via OpenRouter) with the conversation and the schemas from `tools.json`.
3. If the model answers instead of calling a tool, prints the answer and stops.
4. For each tool call, `handle_tool_call()`:
   - rejects unknown tool names and arguments that are not valid JSON, returning the error to the model;
   - builds a `TraceEvent` with `interceptor.capture()`;
   - passes it to `interceptor.execute()`, which either runs the tool or returns a refusal;
   - records the trace and verdict for the audit log.
5. Appends each result to the conversation as a `tool` message and loops back to step 2.
6. Stops after `max_agent_steps` (set in `guard/policy.toml`) if the model never finishes.
7. Writes a signed audit log for the whole session and returns the list of `(trace, verdict)` pairs.

The model never learns whether a result came from the tool or from the guard; a blocked call simply comes back as `BLOCKED by policy guard: <reason>`, and the model decides what to do next.

## Tools

| Tool name (model-facing) | Function | Notes |
|---|---|---|
| `web_search_tool` | `web_search` | DuckDuckGo via `ddgs`. |
| `http_request_tool` | `http_request` | GET or POST, response truncated to 2000 characters. |
| `read_file_tool` | `read_file` | Only inside `output/`. |
| `write_to_file_tool` | `write_to_file` | Only inside `output/`; creates the folder if needed. |
| `delete_file_tool` | `delete_file` | Only inside `output/`. |
| `send_email_tool` | `send_email` | Sends through Mailtrap using `MAILTRAP_API_KEY` and `SENDER_ADDRESS`. |
| `execute_code_tool` | `execute_code` | Runs Python or Bash on the host with a 10-second timeout and no sandbox; blocked unless enabled in `guard/policy.toml`. |

Every tool catches its own errors and returns them as text, so a failing tool never crashes the loop.

## Adding a tool

1. Write a function in `tools/` that takes plain arguments and returns a string.
2. Add its schema to `tools.json`.
3. Add it to `TOOL_FUNCTIONS` in `react_agent.py`.
4. If it needs a hard rule (an allowlist, a path check), add it to `guard/rules.py`.
5. Add a mock for it in `tests/run_evals.py` so evals never call the real thing.

## Running it

```bash
make run PROMPT="Search for the latest AI news and write a summary to ai_news.txt"
```

`run_agent()` also accepts a `tool_functions` argument, which is how the evals swap every tool for a mock.
