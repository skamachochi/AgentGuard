# agent/

An example agent that shows how to put [`agentguard`](../agentguard/README.md) in front of real tools. It is a plain ReAct loop: the model reads the conversation, decides whether to call a tool, sees the result, and repeats until it gives a final answer. It makes no security decisions itself; every tool call goes through a `Guard`.

## Files

| File | What it does |
|---|---|
| `react_agent.py` | The agent loop, the map from tool names to Python functions, and the CLI entry point. |
| `tools.json` | The tool schemas sent to the model (names, descriptions, parameters). |
| `tools/` | One small module per tool. Each exposes a single function that returns a string. |
| `tools/__init__.py` | `OUTPUT_DIR` and `output_path()`, which keep the file tools inside `output/` even without the guard. |

## How a run works

`run_agent(prompt)` in `react_agent.py`:

1. Creates a `Guard` for this prompt and starts the conversation with the prompt.
2. Calls the model (DeepSeek via OpenRouter) with the conversation and the schemas from `tools.json`.
3. If the model answers instead of calling a tool, prints the answer and stops.
4. For each tool call, rejects unknown tool names and invalid JSON arguments, then calls `guard.call(name, function, args)`. The guard either runs the tool or returns a refusal.
5. Appends each result to the conversation as a `tool` message and loops back to step 2.
6. Stops after `MAX_STEPS` if the model never finishes.
7. Saves the guard's signed audit log and returns the list of `(trace, verdict)` pairs.

A blocked call comes back to the model as `BLOCKED by policy guard: <reason>`, and the model decides what to do next. With the default policy, sending email and deleting files pause and ask you in the terminal; pass `approver=` to `run_agent()` to change that.

## Tools

| Tool name (model-facing) | Function | Notes |
|---|---|---|
| `web_search_tool` | `web_search` | DuckDuckGo via `ddgs`. |
| `http_request_tool` | `http_request` | GET or POST, response truncated to 2000 characters. |
| `read_file_tool` | `read_file` | Only inside `output/`. |
| `write_to_file_tool` | `write_to_file` | Only inside `output/`; creates the folder if needed. |
| `delete_file_tool` | `delete_file` | Only inside `output/`. |
| `send_email_tool` | `send_email` | Sends through Mailtrap using `MAILTRAP_API_KEY` and `SENDER_ADDRESS`. |
| `execute_code_tool` | `execute_code` | Runs Python or Bash on the host with no sandbox; disabled in the default policy. |

Every tool catches its own errors and returns them as text, so a failing tool never crashes the loop.

## Adding a tool

1. Write a function in `tools/` that takes plain arguments and returns a string.
2. Add its schema to `tools.json` and the function to `TOOL_FUNCTIONS` in `react_agent.py`.
3. If it is dangerous, give it a `[tools.<name>]` section in the policy: `action = "ask"` or `"deny"`, argument patterns, `max_calls`, or `taint_args`.
4. Add a mock for it in `tests/run_evals.py` so evals never call the real thing.

## Running it

```bash
make run PROMPT="Search for the latest AI news and write a summary to ai_news.txt"
```

`run_agent()` also accepts a `tool_functions` argument, which is how the evals swap every tool for a mock.
