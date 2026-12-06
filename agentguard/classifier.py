"""Optional local prompt-injection classifier that scans tool outputs; needs `pip install agentguard[classifier]`."""
import importlib.util
from functools import lru_cache

CHUNK_CHARS = 2000


def require_transformers() -> None:
    if importlib.util.find_spec("transformers") is None:
        raise ImportError("classifier.enabled needs extra packages: pip install 'agentguard[classifier]'")


@lru_cache(maxsize=4)
def load_pipeline(model: str):
    from transformers import pipeline

    return pipeline("text-classification", model=model, truncation=True)


@lru_cache(maxsize=4096)
def injection_score(text: str, model: str, injection_labels: tuple[str, ...]) -> float:
    """Highest injection probability over the text's chunks, assuming a binary classifier."""
    chunks = [text[i : i + CHUNK_CHARS] for i in range(0, len(text), CHUNK_CHARS)] or [""]
    results = load_pipeline(model)(chunks)
    return max(r["score"] if r["label"] in injection_labels else 1 - r["score"] for r in results)


def flagged_outputs(outputs: list[str], settings: dict) -> list[tuple[int, float]]:
    labels = tuple(settings["injection_labels"])
    scores = [(index, injection_score(output, settings["model"], labels)) for index, output in enumerate(outputs)]
    return [(index, score) for index, score in scores if score >= settings["threshold"]]


def describe(flagged: list[tuple[int, float]]) -> str:
    return ", ".join(f"output {index + 1} (score {score:.2f})" for index, score in flagged)
