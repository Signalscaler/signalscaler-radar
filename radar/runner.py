"""Run one client end to end: AI prompts, SERPs, GSC, scoring, report, cost log."""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone

import httpx

from . import mock
from .config import ClientConfig, client_data_dir, load_settings
from .costs import CostLog, token_cost
from .engines import EngineAnswer, get_engine
from .extract import analyse_answer
from .report import render_markdown
from .scoring import recommend, score_run

log = logging.getLogger("radar")
LLM_ENGINES = {"chatgpt", "perplexity", "gemini"}


def run_client(client: ClientConfig, *, use_mock: bool = False, max_prompts: int | None = None,
               workers: int = 4, skip_gsc: bool = False) -> dict:
    settings = load_settings()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = client_data_dir(client.slug)
    run_dir = base / "runs" / run_id
    run_dir.mkdir(parents=True)
    # Mock runs log to a separate file so they never pollute real spend.
    costs = CostLog(client.slug, run_id, base / ("costs.mock.jsonl" if use_mock else "costs.jsonl"))
    prompts = client.prompts[:max_prompts] if max_prompts else client.prompts
    http = httpx.Client(timeout=120)

    # 1. AI engines: every prompt x market x engine
    jobs = [(e, m, p) for e in client.engines if e in LLM_ENGINES for m in client.markets for p in prompts]

    def do(job):
        engine, market, prompt = job
        cfg = settings["engines"][engine]
        ask = mock.mock_ask(engine, client) if use_mock else get_engine(engine)
        try:
            ans = ask(prompt, cfg, market.country, http)
        except Exception as exc:  # keep the run going; record the failure
            log.warning("%s failed for %r: %s", engine, prompt, exc)
            ans = EngineAnswer(engine=engine, prompt=prompt, error=str(exc)[:300])
        ans.market = market.country
        if not ans.error:
            exact = ans.cost_usd is not None
            usd = ans.cost_usd if exact else token_cost(cfg, ans.input_tokens, ans.output_tokens, ans.searches)
            costs.add(engine, "prompt", usd, estimated=not exact, searches=ans.searches,
                      model=ans.model, market=market.country, in_tok=ans.input_tokens, out_tok=ans.output_tokens)
        return ans

    with ThreadPoolExecutor(max_workers=workers) as pool:
        answers = list(pool.map(do, jobs))

    # 2. Google SERP + AI Overviews per keyword x market
    serps = []
    if client.keywords:
        from .dataforseo import SerpResult, fetch_serp
        for m in client.markets:
            for kw in client.keywords:
                if use_mock:
                    serps.append(mock.mock_serp(client, kw, m.country))
                    continue
                try:
                    s = fetch_serp(kw, m.location_code, m.language_code, m.country, settings["dataforseo"], http)
                except Exception as exc:
                    log.warning("DataForSEO failed for %r: %s", kw, exc)
                    s = SerpResult(keyword=kw, country=m.country, error=str(exc)[:300])
                if s.cost_usd or not s.error:
                    costs.add("dataforseo", "serp_live_advanced", s.cost_usd, estimated=False,
                              keyword=kw, market=m.country)
                serps.append(asdict(s))

    # Google AI Overviews count as an engine (the keyword is the "prompt").
    ai_rows = []
    for a in answers:
        row = {"engine": a.engine, "market": a.market, "prompt": a.prompt, "error": a.error}
        if not a.error:
            row.update(analyse_answer(a.text, a.citations, client))
        ai_rows.append(row)
    if "google_aio" in client.engines:
        for s in serps:
            if s["has_ai_overview"] and not s["error"]:
                row = {"engine": "google_aio", "market": s["country"], "prompt": s["keyword"], "error": ""}
                row.update(analyse_answer(s["ai_overview_text"], s["ai_overview_sources"], client))
                ai_rows.append(row)

    # 3. Search Console (client's own property only)
    gsc = None
    if client.gsc_property and not skip_gsc and not use_mock:
        try:
            from .gsc import fetch_gsc
            gsc = fetch_gsc(client.gsc_property, client.gsc_days)
        except Exception as exc:
            log.warning("Search Console failed: %s", exc)
            gsc = {"error": str(exc)[:300]}

    # 4. Score, recommend, report
    result = score_run(client, ai_rows, serps, settings["scoring"])
    result["fixes"] = recommend(client, result)
    result["cost"] = costs.summary()
    result["gsc"] = gsc
    failures: dict[str, list[str]] = {}
    for r in [*ai_rows, *({"engine": "dataforseo", **s} for s in serps)]:
        if r.get("error"):
            failures.setdefault(r["engine"], []).append(r["error"])
    result["failures"] = {k: {"count": len(v), "error": v[0]} for k, v in failures.items()}
    meta = {"client": client.slug, "name": client.name, "domain": client.domain, "run_id": run_id,
            "mock": use_mock, "prompts": len(prompts), "markets": [m.country for m in client.markets],
            "engines": client.engines}
    result["meta"] = meta

    _write_jsonl(run_dir / "answers.jsonl", [{k: v for k, v in asdict(a).items() if k != "raw"} for a in answers])
    _write_jsonl(run_dir / "raw.jsonl", [{"engine": a.engine, "prompt": a.prompt, "market": a.market, "raw": a.raw}
                                         for a in answers if a.raw])
    _write_jsonl(run_dir / "ai_rows.jsonl", ai_rows)
    _write_jsonl(run_dir / "serp.jsonl", serps)
    (run_dir / "result.json").write_text(json.dumps(result, indent=2, default=str))
    (run_dir / "report.md").write_text(render_markdown(client, result))
    result["run_dir"] = str(run_dir)
    return result


def _write_jsonl(path, rows):
    with path.open("w") as f:
        for r in rows:
            f.write(json.dumps(r, default=str) + "\n")
