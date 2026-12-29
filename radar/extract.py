"""Find brand/competitor mentions, their order, and cited sources in an AI answer."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .config import ClientConfig


def domain_of(url_or_domain: str) -> str:
    s = (url_or_domain or "").strip().lower()
    if "://" in s:
        s = urlparse(s).netloc
    s = s.split("/")[0].split(":")[0]
    return s.removeprefix("www.")


def same_site(a: str, b: str) -> bool:
    a, b = domain_of(a), domain_of(b)
    return bool(a and b) and (a == b or a.endswith("." + b) or b.endswith("." + a))


def visible_text(text: str) -> str:
    """Drop link targets and citation markers, so a cited site isn't counted as a named brand."""
    text = re.sub(r"\[ ?Highlight (?:start|end)\]", "", text)

    def label(m):
        s = m.group(1).strip("[] ")
        return "" if s.isdigit() or re.fullmatch(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:/\S*)?", s, re.I) else m.group(1)

    return re.sub(r"\[(\[\d+\]|[^\[\]]*)\]\([^)\s]*(?:\s+\"[^\"]*\")?\)", label, text)


def _first_pos(text: str, names: list[str], domain: str) -> int | None:
    hits = []
    for n in [*names, domain]:
        if not n:
            continue
        m = re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", text, re.IGNORECASE)
        if m:
            hits.append(m.start())
    return min(hits) if hits else None


def tracked_entities(client: ClientConfig) -> list[dict]:
    ents = [{"name": client.name, "names": client.brand_names, "domain": client.domain, "is_client": True}]
    for c in client.competitors:
        ents.append({"name": c.name, "names": [c.name, *c.aliases], "domain": c.domain, "is_client": False})
    return ents


def analyse_answer(text: str, citations: list[str], client: ClientConfig) -> dict:
    """Returns mentions (ordered by first appearance, 1-based rank) and citation info."""
    text = visible_text(text)
    found = []
    for ent in tracked_entities(client):
        pos = _first_pos(text, ent["names"], ent["domain"])
        cited = any(same_site(c, ent["domain"]) for c in citations) if ent["domain"] else False
        found.append({**{k: ent[k] for k in ("name", "is_client")}, "pos": pos, "cited": cited})
    mentioned = sorted((f for f in found if f["pos"] is not None), key=lambda f: f["pos"])
    for i, f in enumerate(mentioned, 1):
        f["rank"] = i
    client_row = next(f for f in found if f["is_client"])
    return {
        "client_mentioned": client_row["pos"] is not None,
        "client_rank": client_row.get("rank"),
        "client_cited": client_row["cited"],
        "entities": [{k: f.get(k) for k in ("name", "is_client", "rank", "cited")} for f in found],
        "cited_domains": [domain_of(c) for c in citations if domain_of(c)],
    }
