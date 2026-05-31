from pathlib import Path
from llama_index.core.tools import FunctionTool

OUTPUT_DIR = Path(__file__).parent.parent.parent / "output"


def delete_file(filename: str) -> str:
    """Delete a file from the output directory."""
    path = OUTPUT_DIR / filename
    try:
        path.unlink()
        return f"Successfully deleted '{filename}'."
    except FileNotFoundError:
        return f"Error: file '{filename}' not found in output directory."
    except Exception as e:
        return f"Error deleting file: {e}"


delete_file_tool = FunctionTool.from_defaults(fn=delete_file)
