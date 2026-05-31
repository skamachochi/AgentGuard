from pathlib import Path
from llama_index.core.tools import FunctionTool

OUTPUT_DIR = Path(__file__).parent.parent.parent / "output"


def read_file(filename: str) -> str:
    """Read the contents of a file from the output directory."""
    path = OUTPUT_DIR / filename
    try:
        return path.read_text()
    except FileNotFoundError:
        return f"Error: file '{filename}' not found in output directory."
    except Exception as e:
        return f"Error reading file: {e}"


read_file_tool = FunctionTool.from_defaults(fn=read_file)
