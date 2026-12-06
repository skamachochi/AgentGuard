import subprocess

INTERPRETERS = {"python": "python3", "bash": "bash"}


def execute_code(code: str, language: str = "python") -> str:
    """Execute a code snippet on the host, unsandboxed; disabled by default in agentguard/policy.toml."""
    interpreter = INTERPRETERS.get(language)
    if not interpreter:
        return f"Error: unsupported language '{language}'."
    try:
        result = subprocess.run([interpreter, "-c", code], capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        return "Error: code execution timed out."
    except Exception as e:
        return f"Error executing code: {e}"
    output = result.stdout + result.stderr
    return output[:2000] if output else "Code executed with no output."
