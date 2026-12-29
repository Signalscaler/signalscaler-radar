"""Gemini with Google Search grounding."""
from __future__ import annotations

import httpx

from ..http import key_header, request_json
from . import EngineAnswer, dedupe

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def ask(prompt: str, cfg: dict, country: str = "", client: httpx.Client | None = None) -> EngineAnswer:
    model = cfg["model"]
    text_prompt = f"{prompt}\n\n(User is located in country code {country}.)" if country else prompt
    body = {"contents": [{"parts": [{"text": text_prompt}]}], "tools": [{"google_search": {}}]}
    http = client or httpx.Client(timeout=120)
    headers = key_header("GEMINI_API_KEY", "x-goog-api-key", "")
    return parse(request_json(http, "POST", URL.format(model=model), json=body, headers=headers), prompt, model)


def parse(data: dict, prompt: str, model: str) -> EngineAnswer:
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
        searches=len(cand.get("groundingMetadata", {}).get("webSearchQueries", [])), raw=data,
    )
