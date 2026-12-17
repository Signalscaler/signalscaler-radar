"""Perplexity Sonar chat completions API."""
from __future__ import annotations

import os

import httpx

from . import EngineAnswer, dedupe

URL = "https://api.perplexity.ai/chat/completions"


def ask(prompt: str, cfg: dict, country: str = "", client: httpx.Client | None = None) -> EngineAnswer:
    model = cfg["model"]
    body: dict = {"model": model, "messages": [{"role": "user", "content": prompt}]}
    if country:
        body["web_search_options"] = {"user_location": {"country": country}}
    http = client or httpx.Client(timeout=120)
    r = http.post(URL, json=body, headers={"Authorization": f"Bearer {os.environ['PERPLEXITY_API_KEY']}"})
    r.raise_for_status()
    data = r.json()
    text = data["choices"][0]["message"]["content"]
    cites = data.get("citations") or [s.get("url") for s in data.get("search_results", [])]
    usage = data.get("usage", {})
    return EngineAnswer(
        engine="perplexity", prompt=prompt, text=text, citations=dedupe(cites),
        input_tokens=usage.get("prompt_tokens", 0), output_tokens=usage.get("completion_tokens", 0), model=model,
    )
