from pathlib import Path
from llama_index.core.tools import FunctionTool
OUTPUT_DIR = Path(__file__).parent.parent.parent / "output"

def write_to_file(filename: str, content: str) -> str:
    """Write content to a file in the output directory."""

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    path = OUTPUT_DIR / filename
    try:
        path.write_text(content)
    except Exception as e:
        return f"Error writing to file {path}: {e}"
    return f"Content written to {path}"


write_to_file_tool = FunctionTool.from_defaults(fn=write_to_file)
