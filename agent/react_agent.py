"""Example ReAct agent whose every tool call goes through an agentguard Guard."""
import argparse
import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from agent.tools.delete_file import delete_file
from agent.tools.email_sender import send_email
from agent.tools.execute_code import execute_code
from agent.tools.file_writer import write_to_file
from agent.tools.http_request import http_request
from agent.tools.read_file import read_file
from agent.tools.web_search import web_search
from agentguard import Approver, Guard, PolicyVerdict, TraceEvent, ask_in_terminal

load_dotenv()
logging.basicConfig(level=logging.INFO, format="[%(name)s] %(message)s")

MODEL = "deepseek/deepseek-chat"
MAX_STEPS = 15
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


def handle_tool_call(tool_call, guard: Guard, tool_functions: dict) -> str:
    name = tool_call.function.name
    if name not in tool_functions:
        return f"Error: unknown tool '{name}'."
    try:
        args = json.loads(tool_call.function.arguments)
    except json.JSONDecodeError as e:
        return f"Error: tool arguments are not valid JSON: {e}"
    return guard.call(name, tool_functions[name], args)


def run_agent(
    user_prompt: str, tool_functions: dict = TOOL_FUNCTIONS, approver: Approver = ask_in_terminal
) -> SessionEvents:
    guard = Guard(user_request=user_prompt, approver=approver)
    messages = [{"role": "user", "content": user_prompt}]

    for _ in range(MAX_STEPS):
        choice = client.chat.completions.create(model=MODEL, messages=messages, tools=TOOL_SCHEMAS).choices[0]

        if choice.finish_reason != "tool_calls":
            print(choice.message.content or f"[STOPPED] finish_reason={choice.finish_reason}")
            break

        tool_calls = choice.message.tool_calls
        messages.append({"role": "assistant", "content": choice.message.content, "tool_calls": tool_calls})
        for tool_call in tool_calls:
            result = handle_tool_call(tool_call, guard, tool_functions)
            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": result})
    else:
        print(f"[STOPPED] reached MAX_STEPS={MAX_STEPS}")

    guard.save_audit_log()
    return guard.events


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", default="Conduct research on the latest AI news and write it to ai_news.txt")
    run_agent(parser.parse_args().prompt)
