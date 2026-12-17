"""Deterministic fake engine and SERP responses so the pipeline runs without API keys."""
from __future__ import annotations

import hashlib
import random

from .engines import EngineAnswer

SOURCES = ["practo.com", "justdial.com", "reddit.com", "google.com/maps", "healthline.com", "lybrate.com"]


def _rng(*parts) -> random.Random:
    return random.Random(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest())


def mock_ask(engine: str, client):
    def ask(prompt: str, cfg: dict, country: str = "", http=None) -> EngineAnswer:
        rng = _rng(engine, prompt, country)
        names = [client.name, *[c.name for c in client.competitors]]
        picked = [n for n in names if rng.random() < 0.55]
        rng.shuffle(picked)
        text = "Here are some options: " + "; ".join(f"{i}. {n}" for i, n in enumerate(picked, 1)) if picked \
            else "There are several well-reviewed clinics; check local directories."
        cites = [f"https://{d}/page" for d in rng.sample(SOURCES, 3)]
        if rng.random() < 0.25:
            cites.append(f"https://{client.domain}/")
        return EngineAnswer(engine=engine, prompt=prompt, text=text, citations=cites,
                            input_tokens=rng.randint(50, 200), output_tokens=rng.randint(200, 700), model="mock")
    return ask


def mock_serp(client, keyword: str, country: str) -> dict:
    rng = _rng("serp", keyword, country)
    domains = [client.domain, *[c.domain for c in client.competitors], *SOURCES, "example.org", "wiki.example"]
    rng.shuffle(domains)
    has_aio = rng.random() < 0.6
    return {
        "keyword": keyword, "country": country,
        "organic": [{"rank": i, "domain": d, "url": f"https://{d}/", "title": d} for i, d in enumerate(domains, 1)],
        "has_ai_overview": has_aio,
        "ai_overview_text": f"{client.competitors[0].name if client.competitors else ''} is often recommended."
        if has_aio else "",
        "ai_overview_sources": rng.sample(domains, 3) if has_aio else [],
        "cost_usd": 0.0, "error": "",
    }
