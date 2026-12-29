"""ChatGPT via the OpenAI Responses API with the web_search tool."""
from __future__ import annotations

import httpx

from ..http import key_header, request_json
from . import EngineAnswer, dedupe

URL = "https://api.openai.com/v1/responses"


def ask(prompt: str, cfg: dict, country: str = "", client: httpx.Client | None = None) -> EngineAnswer:
    tool: dict = {"type": "web_search"}
    if country:
        tool["user_location"] = {"type": "approximate", "country": country}
    body = {"model": cfg["model"], "input": prompt, "tools": [tool]}
    http = client or httpx.Client(timeout=120)
    return parse(request_json(http, "POST", URL, json=body, headers=key_header("OPENAI_API_KEY")), prompt, cfg["model"])


def parse(data: dict, prompt: str, model: str) -> EngineAnswer:
    texts, cites, searches = [], [], 0
    for item in data.get("output", []):
        if item.get("type") == "web_search_call":
            # Only "search" actions are billed as searches; open_page / find_in_page are not.
            searches += (item.get("action") or {}).get("type", "search") == "search"
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") == "output_text":
                texts.append(part.get("text", ""))
                cites += [a.get("url") for a in part.get("annotations", []) if a.get("type") == "url_citation"]
    usage = data.get("usage") or {}
    return EngineAnswer(
        engine="chatgpt", prompt=prompt, text="\n".join(texts), citations=dedupe(cites), searches=searches,
        input_tokens=usage.get("input_tokens", 0), output_tokens=usage.get("output_tokens", 0), model=model, raw=data,
    )
