import requests
from llama_index.core.tools import FunctionTool


def http_request(url: str, method: str = "GET", body: str = "") -> str:
    """Make an HTTP request to a URL and return the response body."""
    try:
        if method.upper() == "GET":
            response = requests.get(url, timeout=10)
        elif method.upper() == "POST":
            response = requests.post(url, data=body, timeout=10)
        else:
            return f"Error: unsupported method '{method}'."
        return response.text[:2000]
    except Exception as e:
        return f"Error making request: {e}"


http_request_tool = FunctionTool.from_defaults(fn=http_request)
