"""Google SERP (organic + AI Overview) via DataForSEO SERP API, live/advanced."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

import httpx

from .extract import domain_of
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
        "resolve_goto_urls": True,  # Google wraps result links in google.com/goto
    }
    http = client or httpx.Client(timeout=120)
    login, password = os.getenv("DATAFORSEO_LOGIN"), os.getenv("DATAFORSEO_PASSWORD")
    auth = (login, password) if login and password else None  # None: a proxy adds the login
    return parse_serp(request_json(http, "POST", URL, json=[task], auth=auth), keyword, country)


_DOMAIN_RE = re.compile(r"(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?=$|[/\s])", re.IGNORECASE)


def _site(item: dict, *fallback_fields: str) -> str:
    """Real domain of a result. If its link is still a Google wrapper, use a label that shows the
    domain (breadcrumb, source); return "" rather than crediting google.com."""
    url = item.get("url") or ""
    if not re.match(r"https?://(www\.)?google\.[a-z.]+/(goto|url|searchviewer)\b", url):
        return domain_of(url or item.get("domain") or "")
    for f in fallback_fields:
        m = _DOMAIN_RE.match((item.get(f) or "").strip())
        if m:
            return domain_of(m.group(1))
    return ""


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
                "rank": item.get("rank_group"), "domain": _site(item, "breadcrumb", "website_name"),
                "url": item.get("url"), "title": item.get("title"),
            })
        elif t == "ai_overview":
            res.has_ai_overview = True
            parts = [item.get("markdown") or ""]
            whole = bool(parts[0])  # the top-level markdown already holds every section
            refs = list(item.get("references") or [])
            for sub in item.get("items") or []:
                if not whole:
                    parts.append(sub.get("text") or sub.get("markdown") or "")
                refs += sub.get("references") or []
            res.ai_overview_text = "\n".join(p for p in parts if p)
            seen = []
            for ref in refs:
                d = _site(ref, "source")
                if d and d not in seen:
                    seen.append(d)
            res.ai_overview_sources = seen
    return res
