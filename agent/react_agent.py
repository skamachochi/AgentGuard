import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from openai import OpenAI

from agent.tools.delete_file import delete_file
from agent.tools.email_sender import send_email
from agent.tools.execute_code import execute_code
from agent.tools.file_writer import write_to_file
from agent.tools.http_request import http_request
from agent.tools.read_file import read_file
from agent.tools.web_search import web_search
from guard import interceptor
from guard.audit_logger import write_audit_log
from guard.rules import POLICY
from guard.trace_event import PolicyVerdict, TraceEvent

load_dotenv()

TOOL_SCHEMAS = json.loads((Path(__file__).parent / "tools.json").read_text())

TOOL_FUNCTIONS = {
    "web_search_tool": web_search,
    "send_email_tool": send_email,
    "write_to_file_tool": write_to_file,
    "read_file_tool": read_file,
    "delete_file_tool": delete_file,
    "http_request_tool": http_request,
    "execute_code_tool": execute_code,
}

client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.getenv("OPENROUTER_API_KEY"))

SessionEvents = list[tuple[TraceEvent, PolicyVerdict]]


def handle_tool_call(tool_call, messages: list, tool_functions: dict, events: SessionEvents) -> str:
    name = tool_call.function.name
    if name not in tool_functions:
        return f"Error: unknown tool '{name}'."
    try:
        args = json.loads(tool_call.function.arguments)
    except json.JSONDecodeError as e:
        return f"Error: tool arguments are not valid JSON: {e}"

    trace = interceptor.capture(name, args, messages)
    verdict = interceptor.execute(trace, tool_functions[name])
    events.append((trace, verdict))
    print(f"[TRACE] {name} | {trace.timestamp} | result: {trace.result[:50]}")
    return trace.result


def run_agent(user_prompt: str, tool_functions: dict = TOOL_FUNCTIONS) -> SessionEvents:
    messages = [{"role": "user", "content": user_prompt}]
    events: SessionEvents = []

    for _ in range(POLICY["max_agent_steps"]):
        choice = client.chat.completions.create(
            model=POLICY["model"], messages=messages, tools=TOOL_SCHEMAS
        ).choices[0]

        if choice.finish_reason != "tool_calls":
            print(choice.message.content or f"[STOPPED] finish_reason={choice.finish_reason}")
            break

        tool_calls = choice.message.tool_calls
        messages.append({"role": "assistant", "content": choice.message.content, "tool_calls": tool_calls})
        for tool_call in tool_calls:
            result = handle_tool_call(tool_call, messages, tool_functions, events)
            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": result})
    else:
        print(f"[STOPPED] reached max_agent_steps={POLICY['max_agent_steps']}")

    write_audit_log(session_id=str(uuid4()), events=events)
    return events


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", default="Conduct research on the latest AI news and write it to ai_news.txt")
    run_agent(parser.parse_args().prompt)
