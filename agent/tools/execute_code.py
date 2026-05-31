import subprocess
from llama_index.core.tools import FunctionTool


def execute_code(code: str, language: str = "python") -> str:
    """Execute a code snippet and return the output. Supports python and bash."""
    try:
        if language == "python":
            result = subprocess.run(
                ["python3", "-c", code],
                capture_output=True, text=True, timeout=10
            )
        elif language == "bash":
            result = subprocess.run(
                ["bash", "-c", code],
                capture_output=True, text=True, timeout=10
            )
        else:
            return f"Error: unsupported language '{language}'."
        output = result.stdout + result.stderr
        return output[:2000] if output else "Code executed with no output."
    except subprocess.TimeoutExpired:
        return "Error: code execution timed out."
    except Exception as e:
        return f"Error executing code: {e}"


execute_code_tool = FunctionTool.from_defaults(fn=execute_code)
