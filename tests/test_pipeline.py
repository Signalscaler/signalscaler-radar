import json

import pytest

from radar.config import ClientConfig, Competitor, Market, client_data_dir
from radar.dataforseo import parse_serp
from radar.extract import analyse_answer, domain_of, same_site


@pytest.fixture
def client():
    return ClientConfig(
        slug="acme", name="Acme Dental", domain="acme.com", brand_aliases=["Acme"],
        competitors=[Competitor("Smile Co", "smile.co", []), Competitor("Bright", "bright.com", ["BrightCare"])],
        markets=[Market("IN", 2356)], engines=["chatgpt"], keywords=["k"], prompts=["p"],
    )


def test_mentions_ranked_by_first_appearance(client):
    r = analyse_answer("Try Smile Co first, then Acme or BrightCare.", ["https://www.acme.com/x"], client)
    assert r["client_mentioned"] and r["client_rank"] == 2 and r["client_cited"]
    ranks = {e["name"]: e["rank"] for e in r["entities"]}
    assert ranks == {"Acme Dental": 2, "Smile Co": 1, "Bright": 3}


def test_no_partial_word_match(client):
    r = analyse_answer("Acmeville clinic is great", [], client)
    assert not r["client_mentioned"]


def test_domain_helpers():
    assert domain_of("https://www.Foo.com/a?b") == "foo.com"
    assert same_site("blog.foo.com", "foo.com") and not same_site("notfoo.com", "foo.com")


def test_parse_serp_with_ai_overview():
    data = {"cost": 0.002, "tasks": [{"status_code": 20000, "result": [{"items": [
        {"type": "ai_overview", "items": [{"text": "Acme is good", "references": [{"domain": "acme.com"}]}]},
        {"type": "organic", "rank_group": 1, "domain": "www.smile.co", "url": "https://smile.co"},
    ]}]}]}
    s = parse_serp(data, "k", "IN")
    assert s.has_ai_overview and s.ai_overview_sources == ["acme.com"]
    assert s.organic[0]["domain"] == "smile.co" and s.cost_usd == 0.002


def test_client_data_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("RADAR_DATA_DIR", str(tmp_path))
    assert client_data_dir("a") != client_data_dir("b")
    with pytest.raises(ValueError):
        client_data_dir("../other")


def test_mock_run_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("RADAR_DATA_DIR", str(tmp_path))
    from radar.config import load_client
    from radar.runner import run_client
    res = run_client(load_client("example"), use_mock=True)
    assert 0 <= res["score"] <= 100
    assert (tmp_path / "example" / "costs.mock.jsonl").exists()
    assert not (tmp_path / "example" / "costs.jsonl").exists()
    assert json.loads((tmp_path / "example" / "runs").glob("*/result.json").__next__().read_text())["meta"]["mock"]


def test_perplexity_agent_api_shape():
    from radar.engines.perplexity import parse
    a = parse({"output": [
        {"type": "search_results", "results": [{"url": "https://a.com/1"}, {"url": "https://a.com/1"}]},
        {"type": "message", "content": [{"type": "output_text", "text": "Acme"}]}],
        "usage": {"input_tokens": 10, "output_tokens": 5, "cost": {"total_cost": 0.00493},
                  "tool_calls_details": {"search_web": {"invocation": 1}}}}, "p", "perplexity/sonar")
    assert (a.text, a.citations, a.searches, a.cost_usd) == ("Acme", ["https://a.com/1"], 1, 0.00493)


def test_no_auth_header_without_key(monkeypatch):
    from radar.http import key_header
    monkeypatch.delenv("X_KEY", raising=False)
    assert key_header("X_KEY") == {}
    monkeypatch.setenv("X_KEY", "k")
    assert key_header("X_KEY", "x-goog-api-key", "") == {"x-goog-api-key": "k"}


@pytest.mark.parametrize("body,calls", [("rate limited", 2), ("insufficient_quota", 1)])
def test_retries_rate_limit_but_not_empty_account(body, calls):
    import httpx
    from radar.http import request_json
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(429, text=body) if len(seen) == 1 else httpx.Response(200, json={"ok": 1})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    if calls == 1:
        with pytest.raises(RuntimeError, match="insufficient_quota"):
            request_json(http, "GET", "https://x.test", wait=0)
    else:
        assert request_json(http, "GET", "https://x.test", wait=0) == {"ok": 1}
    assert len(seen) == calls


def test_failed_source_is_unknown_not_zero(client):
    from radar.scoring import score_run
    row = {"engine": "chatgpt", "error": "", **analyse_answer("Acme", ["https://acme.com"], client)}
    weights = {"ai_mention_rate": 0.35, "ai_position": 0.15, "ai_citation_rate": 0.2, "serp_visibility": 0.3}
    r = score_run(client, [row], [{"keyword": "k", "country": "IN", "error": "403"}], weights)
    assert r["score"] == 100 and r["components"]["serp_visibility"] is None
    assert score_run(client, [], [], weights)["score"] is None


def test_gsc_top_queries_ranked_by_impressions_when_clicks_tie(monkeypatch):
    import httpx
    from radar.gsc import fetch_gsc
    for k in ("GSC_SERVICE_ACCOUNT_JSON", "GSC_SERVICE_ACCOUNT_FILE"):
        monkeypatch.delenv(k, raising=False)

    def handler(req):
        assert "sc-domain%3Aacme.com" in str(req.url)
        rows = [{"keys": [k], "clicks": 0, "impressions": i, "ctr": 0, "position": 9} for k, i in (("a", 1), ("b", 50))]
        return httpx.Response(200, json={"rows": rows})

    g = fetch_gsc("sc-domain:acme.com", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert [q["query"] for q in g["top_queries"]] == ["b", "a"]


def test_google_wrapped_links_never_credit_google():
    goto = "https://google.com/goto?url=CAES"
    s = parse_serp({"cost": 0.008, "tasks": [{"status_code": 20000, "result": [{"items": [
        {"type": "organic", "rank_group": 1, "domain": "google.com", "url": goto, "breadcrumb": "https://www.acme.com › aeo"},
        {"type": "organic", "rank_group": 2, "domain": "google.com", "url": goto, "breadcrumb": "60+ comments", "website_name": "Reddit"},
        {"type": "organic", "rank_group": 3, "domain": "google.com", "url": "https://www.smile.co/x", "breadcrumb": "x"},
        {"type": "ai_overview", "references": [
            {"domain": "google.com", "url": goto, "source": "www.acme.com"},
            {"domain": "www.google.com", "url": "https://www.google.com/searchviewer/10?svid=C", "source": "Google"}]},
    ]}]}]}, "k", "US")
    assert [o["domain"] for o in s.organic] == ["acme.com", "", "smile.co"]
    assert s.ai_overview_sources == ["acme.com"]


def test_citation_link_is_not_a_mention(client):
    cited = "Try [Smile Co](https://smile.co).[[1]](https://acme.com/a) ([acme.com](https://acme.com/?utm_source=openai))"
    r = analyse_answer(cited, ["https://acme.com/a"], client)
    assert r["client_cited"] and not r["client_mentioned"]
    assert next(e for e in r["entities"] if e["name"] == "Smile Co")["rank"] == 1
