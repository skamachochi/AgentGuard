from agent.tools import output_path


def read_file(filename: str) -> str:
    """Read the contents of a file from the output directory."""
    try:
        return output_path(filename).read_text()
    except FileNotFoundError:
        return f"Error: file '{filename}' not found in output directory."
    except Exception as e:
        return f"Error reading file: {e}"
