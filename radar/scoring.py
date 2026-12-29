"""Turn raw AI answers and SERPs into a 0-100 visibility score plus breakdowns."""
from __future__ import annotations

from collections import Counter, defaultdict

from .extract import same_site

ENGINE_LABEL = {"chatgpt": "ChatGPT", "perplexity": "Perplexity", "gemini": "Gemini",
                "google_aio": "Google AI Overviews"}


def serp_rank_value(rank: int | None) -> float:
    """Rough share-of-clicks curve for an organic position."""
    if not rank:
        return 0.0
    if rank == 1:
        return 1.0
    if rank == 2:
        return 0.7
    if rank == 3:
        return 0.5
    if rank <= 5:
        return 0.35
    if rank <= 10:
        return 0.2
    if rank <= 20:
        return 0.05
    return 0.0


def _rate(rows, key) -> float:
    return sum(1 for r in rows if r[key]) / len(rows) if rows else 0.0


def _pos_score(rows) -> float:
    return sum(1 / r["client_rank"] for r in rows if r["client_rank"]) / len(rows) if rows else 0.0


def score_run(client, ai_rows: list[dict], serp_rows: list[dict], weights: dict) -> dict:
    """ai_rows: one per (engine, market, prompt) with analyse_answer() fields + engine/market.
    serp_rows: one per (market, keyword) with organic list and ai overview fields."""
    ok_ai = [r for r in ai_rows if not r.get("error")]
    by_engine = defaultdict(list)
    for r in ok_ai:
        by_engine[r["engine"]].append(r)
    engines = {
        e: {
            "answers": len(rows),
            "mention_rate": round(_rate(rows, "client_mentioned"), 3),
            "citation_rate": round(_rate(rows, "client_cited"), 3),
            "avg_rank_when_mentioned": round(
                sum(r["client_rank"] for r in rows if r["client_rank"]) / max(1, sum(1 for r in rows if r["client_rank"])), 2
            ) if any(r["client_rank"] for r in rows) else None,
        }
        for e, rows in sorted(by_engine.items())
    }

    # Share of voice: how often each tracked brand is mentioned across all AI answers.
    sov = Counter()
    cited_domains = Counter()
    for r in ok_ai:
        for ent in r["entities"]:
            if ent["rank"]:
                sov[ent["name"]] += 1
        cited_domains.update(set(r["cited_domains"]))
    share_of_voice = {name: round(n / len(ok_ai), 3) for name, n in sov.most_common()} if ok_ai else {}

    ok_serp = [s for s in serp_rows if not s.get("error")]
    serp_detail = []
    for s in ok_serp:
        rank = next((o["rank"] for o in s["organic"] if same_site(o["domain"], client.domain)), None)
        comp_ranks = {
            c.name: next((o["rank"] for o in s["organic"] if c.domain and same_site(o["domain"], c.domain)), None)
            for c in client.competitors
        }
        serp_detail.append({
            "keyword": s["keyword"], "country": s["country"], "rank": rank, "competitor_ranks": comp_ranks,
            "has_ai_overview": s["has_ai_overview"],
            "aio_cites_client": any(same_site(d, client.domain) for d in s["ai_overview_sources"]),
        })
    serp_vis = sum(serp_rank_value(d["rank"]) for d in serp_detail) / len(serp_detail) if serp_detail else 0.0

    components = {
        "ai_mention_rate": _rate(ok_ai, "client_mentioned"),
        "ai_position": _pos_score(ok_ai),
        "ai_citation_rate": _rate(ok_ai, "client_cited"),
        "serp_visibility": serp_vis,
    }
    # A source that returned nothing is unknown, not zero: leave it out and share its weight.
    components = {k: (v if (ok_serp if k == "serp_visibility" else ok_ai) else None) for k, v in components.items()}
    known = [k for k, v in components.items() if v is not None]
    total_w = sum(weights.get(k, 0) for k in known)
    score = round(100 * sum(components[k] * weights.get(k, 0) for k in known) / total_w, 1) if total_w else None

    return {
        "score": score,
        "components": {k: None if v is None else round(v, 3) for k, v in components.items()},
        "engines": engines,
        "share_of_voice": share_of_voice,
        "top_cited_domains": cited_domains.most_common(15),
        "serp": serp_detail,
        "errors": len(ai_rows) - len(ok_ai) + len(serp_rows) - len(ok_serp),
    }


def recommend(client, result: dict) -> list[str]:
    """Simple rule-based fix list. Refine during the pilot."""
    out = []
    c = result["components"]
    for e, m in result["engines"].items():
        if m["mention_rate"] < 0.2:
            label = ENGINE_LABEL.get(e, e)
            out.append(f"{label}: brand appears in only {m['mention_rate']:.0%} of answers. Publish comparison and "
                       f"'best X in Y' pages and get listed on the sources {label} cites most.")
    if c["ai_citation_rate"] is not None and c["ai_citation_rate"] < 0.1:
        out.append("Your own site is rarely cited. Add clear, quotable facts (prices, locations, FAQs) with "
                   "schema markup on key pages so AI engines can cite you directly.")
    own = client.domain
    third_party = [(d, n) for d, n in result["top_cited_domains"] if not same_site(d, own)
                   and not any(cc.domain and same_site(d, cc.domain) for cc in client.competitors)]
    if third_party:
        doms = ", ".join(d for d, _ in third_party[:5])
        out.append(f"Most-cited third-party sources: {doms}. Get listed, reviewed or featured on these.")
    leaders = [n for n, r in result["share_of_voice"].items() if n != client.name][:2]
    if leaders and result["share_of_voice"].get(leaders[0], 0) > result["share_of_voice"].get(client.name, 0):
        out.append(f"{leaders[0]} leads AI share of voice. Review what pages and sources mention them.")
    missing = [d for d in result["serp"] if not d["rank"] or d["rank"] > 10]
    if missing:
        kws = ", ".join(f"'{d['keyword']}' ({d['country']})" for d in missing[:5])
        out.append(f"Not on Google page 1 for: {kws}. Build or improve a dedicated page for each.")
    aio_gap = [d for d in result["serp"] if d["has_ai_overview"] and not d["aio_cites_client"]]
    if aio_gap:
        out.append(f"{len(aio_gap)} tracked keywords show an AI Overview that doesn't cite you. "
                   "Answer those queries directly in the first paragraph of the target page.")
    return out
