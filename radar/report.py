"""Markdown report. Feed it into the seo-client-audit skill for the full client write-up."""
from __future__ import annotations

from .scoring import ENGINE_LABEL


def _pct(x) -> str:
    return f"{x:.0%}" if x is not None else "n/a"


def _cell(s: str, limit: int = 80) -> str:
    """Fit free text in a table cell: some Search Console queries are whole AI prompts."""
    s = " ".join(s.split()).replace("|", "\\|")
    return s if len(s) <= limit else s[:limit].rstrip("\\ ") + "…"


def _num(x) -> str:
    return f"{x:.2f}" if x is not None else "n/a"


def render_markdown(client, r: dict) -> str:
    m = r["meta"]
    L = [
        f"# AI Search Visibility Report: {client.name}",
        "",
        f"Domain: {client.domain} · Run: {m['run_id']} · Markets: {', '.join(m['markets'])}"
        + (" · **MOCK DATA**" if m["mock"] else ""),
        "",
        "## Visibility score: " + (f"{r['score']} / 100" if r["score"] is not None else "not enough data"),
        "",
        "| Component | Value |",
        "|---|---|",
        f"| Mentioned in AI answers | {_pct(r['components']['ai_mention_rate'])} |",
        f"| Position score in AI answers | {_num(r['components']['ai_position'])} |",
        f"| Own site cited by AI | {_pct(r['components']['ai_citation_rate'])} |",
        f"| Google organic visibility | {_num(r['components']['serp_visibility'])} |",
        "",
        "## By AI engine",
        "",
        "| Engine | Answers | Mentioned | Cited | Avg rank when mentioned |",
        "|---|---|---|---|---|",
    ]
    for e, s in r["engines"].items():
        L.append(f"| {ENGINE_LABEL.get(e, e)} | {s['answers']} | {_pct(s['mention_rate'])} | "
                 f"{_pct(s['citation_rate'])} | {s['avg_rank_when_mentioned'] or 'n/a'} |")
    L += ["", "## Share of voice vs competitors", "", "| Brand | Share of AI answers |", "|---|---|"]
    for name, v in r["share_of_voice"].items():
        L.append(f"| {'**' + name + '**' if name == client.name else name} | {_pct(v)} |")
    L += ["", "## Most-cited sources", "", "| Domain | Answers citing it |", "|---|---|"]
    for d, n in r["top_cited_domains"]:
        L.append(f"| {d} | {n} |")
    if r["serp"]:
        comps = [c.name for c in client.competitors]
        L += ["", "## Google rankings", "",
              "| Keyword | Market | You | " + " | ".join(comps) + " | AI Overview | Cites you |",
              "|---|---|---|" + "---|" * len(comps) + "---|---|"]
        for d in r["serp"]:
            cr = " | ".join(str(d["competitor_ranks"].get(c) or "-") for c in comps)
            L.append(f"| {d['keyword']} | {d['country']} | {d['rank'] or '-'} | {cr} | "
                     f"{'yes' if d['has_ai_overview'] else 'no'} | {'yes' if d['aio_cites_client'] else 'no'} |")
    g = r.get("gsc")
    if g and not g.get("error"):
        L += ["", f"## Search Console ({g['start']} to {g['end']})", "",
              f"Clicks {g['clicks']:,} · Impressions {g['impressions']:,} · CTR {g['ctr']:.1%} · "
              f"Avg position {g['position']:.1f}", "", "| Top query | Clicks | Impressions | Position |",
              "|---|---|---|---|"]
        for q in g["top_queries"][:15]:
            L.append(f"| {_cell(q['query'])} | {q['clicks']} | {q['impressions']} | {q['position']:.1f} |")
    elif g:
        L += ["", "## Search Console", "", f"Not available: {g['error']}"]
    L += ["", "## Recommended fixes", ""] + [f"{i}. {f}" for i, f in enumerate(r["fixes"], 1)]
    c = r["cost"]
    L += ["", "## Run cost", "",
          f"Total ${c['total_usd']:.4f} over {c['calls']} calls"
          + (" (some costs are estimates from settings.yaml)" if c["has_estimates"] else ""), ""]
    for p, v in c["by_provider"].items():
        L.append(f"- {p}: ${v:.4f}")
    if r.get("failures"):
        L += ["", "## Missing data", "", "These calls failed, so the score leaves them out:", ""]
        for src, f in r["failures"].items():
            L.append(f"- {ENGINE_LABEL.get(src, 'Google results (DataForSEO)')}: {f['count']} failed. {f['error']}")
    return "\n".join(L) + "\n"
