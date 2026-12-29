"""Google SERP (organic + AI Overview) via DataForSEO SERP API, live/advanced."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import httpx

from .http import request_json

URL = "https://api.dataforseo.com/v3/serp/google/organic/live/advanced"


@dataclass
class SerpResult:
    keyword: str
    country: str
    organic: list[dict] = field(default_factory=list)   # [{rank, domain, url, title}]
    ai_overview_text: str = ""
    ai_overview_sources: list[str] = field(default_factory=list)
    has_ai_overview: bool = False
    cost_usd: float = 0.0
    error: str = ""


def fetch_serp(keyword: str, location_code: int, language_code: str, country: str, cfg: dict,
               client: httpx.Client | None = None) -> SerpResult:
    task = {
        "keyword": keyword,
        "location_code": location_code,
        "language_code": language_code,
        "device": cfg.get("device", "desktop"),
        "depth": cfg.get("depth", 20),
        "load_async_ai_overview": True,
    }
    http = client or httpx.Client(timeout=120)
    login, password = os.getenv("DATAFORSEO_LOGIN"), os.getenv("DATAFORSEO_PASSWORD")
    auth = (login, password) if login and password else None  # None: a proxy adds the login
    return parse_serp(request_json(http, "POST", URL, json=[task], auth=auth), keyword, country)


def parse_serp(data: dict, keyword: str, country: str) -> SerpResult:
    res = SerpResult(keyword=keyword, country=country, cost_usd=float(data.get("cost") or 0))
    task = (data.get("tasks") or [{}])[0]
    if task.get("status_code") not in (20000, None):
        res.error = f"{task.get('status_code')}: {task.get('status_message')}"
        return res
    result = (task.get("result") or [{}])[0] or {}
    for item in result.get("items") or []:
        t = item.get("type")
        if t == "organic":
            res.organic.append({
                "rank": item.get("rank_group"), "domain": (item.get("domain") or "").removeprefix("www."),
                "url": item.get("url"), "title": item.get("title"),
            })
        elif t == "ai_overview":
            res.has_ai_overview = True
            parts = [item.get("markdown") or ""]
            refs = list(item.get("references") or [])
            for sub in item.get("items") or []:
                parts.append(sub.get("text") or sub.get("markdown") or "")
                refs += sub.get("references") or []
            res.ai_overview_text = "\n".join(p for p in parts if p)
            seen = []
            for ref in refs:
                d = (ref.get("domain") or ref.get("url") or "").removeprefix("www.")
                if d and d not in seen:
                    seen.append(d)
            res.ai_overview_sources = seen
    return res
