"""Perplexity Sonar through the Agent API (it replaced /chat/completions)."""
from __future__ import annotations

import httpx

from ..http import key_header, request_json
from . import EngineAnswer, dedupe

URL = "https://api.perplexity.ai/v1/responses"


def ask(prompt: str, cfg: dict, country: str = "", client: httpx.Client | None = None) -> EngineAnswer:
    tool: dict = {"type": "web_search"}
    if country:
        tool["user_location"] = {"country": country}
    body = {"model": cfg["model"], "input": prompt, "tools": [tool]}
    http = client or httpx.Client(timeout=120)
    return parse(request_json(http, "POST", URL, json=body, headers=key_header("PERPLEXITY_API_KEY")),
                 prompt, cfg["model"])


def parse(data: dict, prompt: str, model: str) -> EngineAnswer:
    texts, cites = [], []
    for item in data.get("output", []):
        if item.get("type") == "search_results":
            cites += [s.get("url") for s in item.get("results", [])]
        elif item.get("type") == "message":
            texts += [p.get("text", "") for p in item.get("content", []) if p.get("type") == "output_text"]
    usage = data.get("usage") or {}
    searches = ((usage.get("tool_calls_details") or {}).get("search_web") or {}).get("invocation", 0)
    return EngineAnswer(
        engine="perplexity", prompt=prompt, text="\n".join(texts), citations=dedupe(cites), searches=searches,
        input_tokens=usage.get("input_tokens", 0), output_tokens=usage.get("output_tokens", 0), model=model, raw=data,
        cost_usd=(usage.get("cost") or {}).get("total_cost"),
    )
