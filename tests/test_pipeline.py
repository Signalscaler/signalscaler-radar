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
