from agent.tools import OUTPUT_DIR, output_path


def write_to_file(filename: str, content: str) -> str:
    """Write content to a file in the output directory."""
    try:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        path = output_path(filename)
        path.write_text(content)
    except Exception as e:
        return f"Error writing to file '{filename}': {e}"
    return f"Content written to {path}"
