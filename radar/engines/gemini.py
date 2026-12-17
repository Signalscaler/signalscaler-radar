"""Gemini with Google Search grounding."""
from __future__ import annotations

import os

import httpx

from . import EngineAnswer, dedupe

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def ask(prompt: str, cfg: dict, country: str = "", client: httpx.Client | None = None) -> EngineAnswer:
    model = cfg["model"]
    text_prompt = f"{prompt}\n\n(User is located in country code {country}.)" if country else prompt
    body = {"contents": [{"parts": [{"text": text_prompt}]}], "tools": [{"google_search": {}}]}
    http = client or httpx.Client(timeout=120)
    r = http.post(URL.format(model=model), json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    r.raise_for_status()
    data = r.json()
    cand = (data.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
    chunks = cand.get("groundingMetadata", {}).get("groundingChunks", [])
    # Gemini returns vertexaisearch redirect URLs; keep the title (usually the domain) alongside.
    cites = [c["web"].get("title") or c["web"].get("uri") for c in chunks if "web" in c]
    usage = data.get("usageMetadata", {})
    return EngineAnswer(
        engine="gemini", prompt=prompt, text=text, citations=dedupe(cites),
        input_tokens=usage.get("promptTokenCount", 0),
        output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0), model=model,
    )
