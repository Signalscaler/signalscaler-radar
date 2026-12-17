"""AI answer engines. Each returns an EngineAnswer for one prompt."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EngineAnswer:
    engine: str
    prompt: str
    text: str = ""
    citations: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    error: str = ""
    market: str = ""


def get_engine(name: str):
    from . import chatgpt, gemini, perplexity

    return {
        "chatgpt": chatgpt.ask,
        "perplexity": perplexity.ask,
        "gemini": gemini.ask,
    }[name]


def dedupe(urls):
    seen, out = set(), []
    for u in urls:
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    return out
