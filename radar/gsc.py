"""Google Search Console: top queries and totals for a client's own property.

Uses a service account that the client has added as a (restricted) user on their property.
With GSC_SERVICE_ACCOUNT_JSON or GSC_SERVICE_ACCOUNT_FILE set, the token is made here
(needs: pip install '.[gsc]'). With neither set, no token is sent and a proxy is expected to add it.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from urllib.parse import quote

import httpx

from .http import json_or_raise

BASE = "https://searchconsole.googleapis.com/webmasters/v3/sites"
SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


def _auth_header() -> dict[str, str]:
    info, path = os.getenv("GSC_SERVICE_ACCOUNT_JSON"), os.getenv("GSC_SERVICE_ACCOUNT_FILE")
    if not (info or path):
        return {}
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    creds = (service_account.Credentials.from_service_account_info(json.loads(info), scopes=SCOPES) if info
             else service_account.Credentials.from_service_account_file(path, scopes=SCOPES))
    creds.refresh(Request())
    return {"Authorization": f"Bearer {creds.token}"}


def list_sites(client: httpx.Client | None = None) -> list[dict]:
    """Properties the service account can read: [{siteUrl, permissionLevel}]."""
    http = client or httpx.Client(timeout=60)
    return json_or_raise(http.get(BASE, headers=_auth_header())).get("siteEntry", [])


def fetch_gsc(property_url: str, days: int = 28, row_limit: int = 250, client: httpx.Client | None = None) -> dict:
    http = client or httpx.Client(timeout=60)
    headers = _auth_header()
    url = f"{BASE}/{quote(property_url, safe='')}/searchAnalytics/query"
    end = date.today() - timedelta(days=3)  # GSC data lags ~2-3 days
    start = end - timedelta(days=days - 1)
    base = {"startDate": start.isoformat(), "endDate": end.isoformat()}

    def query(**extra) -> list[dict]:
        return json_or_raise(http.post(url, json={**base, **extra}, headers=headers)).get("rows", [])

    totals = query()
    # Google orders ties on clicks alphabetically, so fetch everything (max 25,000) and rank it here.
    rows = query(dimensions=["query"], rowLimit=25000)
    rows = sorted(rows, key=lambda r: (-r["clicks"], -r["impressions"]))[:row_limit]
    by_country = query(dimensions=["country"], rowLimit=25)

    t = totals[0] if totals else {}
    return {
        "start": base["startDate"], "end": base["endDate"],
        "clicks": t.get("clicks", 0), "impressions": t.get("impressions", 0),
        "ctr": t.get("ctr", 0), "position": t.get("position", 0),
        "top_queries": [
            {"query": r["keys"][0], "clicks": r["clicks"], "impressions": r["impressions"],
             "ctr": r["ctr"], "position": r["position"]} for r in rows
        ],
        "countries": [{"country": r["keys"][0], "clicks": r["clicks"], "impressions": r["impressions"]}
                      for r in by_country],
    }
