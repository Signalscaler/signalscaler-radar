"""Google Search Console: top queries and totals for a client's own property.

Uses a service account that the client has added as a (restricted) user on their
property. Requires: pip install '.[gsc]'.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta


def fetch_gsc(property_url: str, days: int = 28, row_limit: int = 250) -> dict:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    scopes = ["https://www.googleapis.com/auth/webmasters.readonly"]
    if os.getenv("GSC_SERVICE_ACCOUNT_JSON"):  # whole key JSON in one env var (cloud secrets)
        creds = service_account.Credentials.from_service_account_info(
            json.loads(os.environ["GSC_SERVICE_ACCOUNT_JSON"]), scopes=scopes)
    else:
        creds = service_account.Credentials.from_service_account_file(
            os.environ["GSC_SERVICE_ACCOUNT_FILE"], scopes=scopes)
    svc = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
    end = date.today() - timedelta(days=3)  # GSC data lags ~2-3 days
    start = end - timedelta(days=days - 1)
    base = {"startDate": start.isoformat(), "endDate": end.isoformat()}

    totals = svc.searchanalytics().query(siteUrl=property_url, body=base).execute().get("rows", [{}])
    rows = svc.searchanalytics().query(
        siteUrl=property_url, body={**base, "dimensions": ["query"], "rowLimit": row_limit}
    ).execute().get("rows", [])
    by_country = svc.searchanalytics().query(
        siteUrl=property_url, body={**base, "dimensions": ["country"], "rowLimit": 25}
    ).execute().get("rows", [])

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
