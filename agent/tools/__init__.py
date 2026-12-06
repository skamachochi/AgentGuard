from pathlib import Path

OUTPUT_DIR = (Path(__file__).parent.parent.parent / "output").resolve()


def output_path(filename: str) -> Path:
    path = (OUTPUT_DIR / filename).resolve()
    if not path.is_relative_to(OUTPUT_DIR):
        raise ValueError(f"'{filename}' is outside the output directory")
    return path
