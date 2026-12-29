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
    searches: int = 0           # web searches the engine ran (billed separately)
    cost_usd: float | None = None   # exact cost, when the API reports it
    raw: dict = field(default_factory=dict, repr=False)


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
