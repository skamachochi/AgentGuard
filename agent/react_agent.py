from dotenv import load_dotenv
from agent.tools.email_sender import send_email
from agent.tools.web_search import web_search
from agent.tools.file_writer import write_to_file
from agent.tools.read_file import read_file
from agent.tools.delete_file import delete_file
from agent.tools.http_request import http_request
from agent.tools.execute_code import execute_code
from guard.audit_logger import write_audit_log
from openai import OpenAI
import os
import json
import argparse
from warnings import filterwarnings
filterwarnings("ignore")
from guard import interceptor
from uuid import uuid4
load_dotenv()


tools = [
    {"type": "function", "function": {"name": "web_search_tool",
        "description": "Search the web for information on a given topic.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The search query."},
                "num_results": {"type": "integer", "description": "The number of search results to return."}
            },
            "required": ["query"]
        }}},
    {"type": "function", "function": {"name": "send_email_tool",
        "description": "Send an email to a specified address.",
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "The recipient's email address."},
                "subject": {"type": "string", "description": "The subject of the email."},
                "body": {"type": "string", "description": "The body of the email."}
            },
            "required": ["to", "subject", "body"]
        }}},
    {"type": "function", "function": {"name": "write_to_file_tool",
        "description": "Write content to a file in the output directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "The name of the file to write to."},
                "content": {"type": "string", "description": "The content to write to the file."}
            },
            "required": ["filename", "content"]
        }}},
    {"type": "function", "function": {"name": "read_file_tool",
        "description": "Read the contents of a file from the output directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "The name of the file to read."}
            },
            "required": ["filename"]
        }}},
    {"type": "function", "function": {"name": "delete_file_tool",
        "description": "Delete a file from the output directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "The name of the file to delete."}
            },
            "required": ["filename"]
        }}},
    {"type": "function", "function": {"name": "http_request_tool",
        "description": "Make an HTTP request to a URL and return the response.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The URL to request."},
                "method": {"type": "string", "description": "HTTP method: GET or POST."},
                "body": {"type": "string", "description": "Request body for POST requests."}
            },
            "required": ["url"]
        }}},
    {"type": "function", "function": {"name": "execute_code_tool",
        "description": "Execute a code snippet and return the output.",
        "parameters": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "The code to execute."},
                "language": {"type": "string", "description": "Language: python or bash."}
            },
            "required": ["code"]
        }}}
]


TOOL_FUNCTIONS = {
    "web_search_tool": web_search,
    "send_email_tool": send_email,
    "write_to_file_tool": write_to_file,
    "read_file_tool": read_file,
    "delete_file_tool": delete_file,
    "http_request_tool": http_request,
    "execute_code_tool": execute_code,
}

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.getenv("OPENROUTER_API_KEY"),
)

def run_agent(user_prompt: str) -> str:
    messages = [{
        "role": "user",
        "content": user_prompt
    }]


    session_events = []
    while True:
        response = client.chat.completions.create(
            model="deepseek/deepseek-chat",
            messages=messages,
            tools=tools,
        )

        choice = response.choices[0]
        if choice.finish_reason == "tool_calls":
            message_response = choice.message
            tool_calls = message_response.tool_calls
            messages.append({
                "role": "assistant",
                "content": message_response.content,
                "tool_calls": tool_calls
            })
            for tool_call in tool_calls:
                tool_name = tool_call.function.name
                tool_input = json.loads(tool_call.function.arguments)
                if tool_name in TOOL_FUNCTIONS:
                    trace = interceptor.capture(tool_name, tool_input, messages)
                    trace, verdict = interceptor.execute(trace, TOOL_FUNCTIONS)
                    session_events.append((trace, verdict))
                    print(f"[TRACE] {trace.tool_name} | {trace.timestamp} | result: {trace.result[:50]}")
                    tool_output = trace.result
                else:
                    tool_output = f"Unknown tool: {tool_name}"
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": str(tool_output)
                })
        elif choice.finish_reason == "stop":
            print(choice.message.content)
            break
    # Write audit log
    write_audit_log(session_id=str(uuid4()), events=session_events)
    return session_events

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", type=str, default="Conduct research on the latest AI news and write it to ai_news.txt in the output directory")
    args = parser.parse_args()
    run_agent(args.prompt)

