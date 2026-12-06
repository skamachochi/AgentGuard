from agent.tools import output_path


def delete_file(filename: str) -> str:
    """Delete a file from the output directory."""
    try:
        output_path(filename).unlink()
        return f"Successfully deleted '{filename}'."
    except FileNotFoundError:
        return f"Error: file '{filename}' not found in output directory."
    except Exception as e:
        return f"Error deleting file: {e}"
