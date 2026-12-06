from pathlib import Path

from agentguard.rules import resolve_inside

OUTPUT_DIR = (Path(__file__).parent.parent.parent / "output").resolve()


def output_path(filename: str) -> Path:
    return resolve_inside(OUTPUT_DIR, filename)
