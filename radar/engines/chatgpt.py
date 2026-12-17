"""ChatGPT via the OpenAI Responses API with the web_search tool."""
from __future__ import annotations

import os

import httpx

from . import EngineAnswer, dedupe

URL = "https://api.openai.com/v1/responses"


def ask(prompt: str, cfg: dict, country: str = "", client: httpx.Client | None = None) -> EngineAnswer:
    model = cfg["model"]
    tool: dict = {"type": "web_search"}
    if country:
        tool["user_location"] = {"type": "approximate", "country": country}
    body = {"model": model, "input": prompt, "tools": [tool]}
    http = client or httpx.Client(timeout=120)
    r = http.post(URL, json=body, headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})
    r.raise_for_status()
    data = r.json()
    texts, cites = [], []
    for item in data.get("output", []):
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") == "output_text":
                texts.append(part.get("text", ""))
                cites += [a.get("url") for a in part.get("annotations", []) if a.get("type") == "url_citation"]
    usage = data.get("usage", {})
    return EngineAnswer(
        engine="chatgpt", prompt=prompt, text="\n".join(texts), citations=dedupe(cites),
        input_tokens=usage.get("input_tokens", 0), output_tokens=usage.get("output_tokens", 0), model=model,
    )
