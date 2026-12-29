# SignalScaler Radar (internal MVP)

Measures how visible a client is in Google and in AI answers (ChatGPT, Perplexity, Gemini,
Google AI Overviews), compares them with competitors, and writes a scored report with fixes.

## What one run does

For one client (`clients/<slug>/client.yaml`):

1. Sends each buyer prompt to ChatGPT (web search), Perplexity Sonar and Gemini (Google Search grounding), once per market.
2. Pulls Google SERPs for each keyword and market from DataForSEO, including AI Overviews.
3. Pulls clicks, impressions and top queries from the client's own Search Console property.
4. Finds brand and competitor mentions, their order in the answer, and which sources were cited.
5. Scores visibility 0-100 (weights in `settings.yaml`), lists fixes, and writes `report.md`.
6. Logs the API cost of every call to `data/<slug>/costs.jsonl`.

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[gsc,dev]'
cp .env.example .env   # add keys; never commit .env
```

In a Claude cloud environment, save the keys as **Network secrets** instead and leave the env vars
unset: the proxy adds the auth header, and Radar sends none. Hosts: `api.openai.com`,
`api.perplexity.ai`, `generativelanguage.googleapis.com` (header `x-goog-api-key`, no prefix),
`api.dataforseo.com` (Basic), `searchconsole.googleapis.com` (GCP access token, scope
`https://www.googleapis.com/auth/webmasters.readonly`).

## Use

```bash
radar list                       # configured clients
radar gsc-sites                  # Search Console properties we can read
radar run example --mock         # full pipeline with fake data, no keys, no spend
radar run acme --max-prompts 5   # small real run to check costs first
radar run --all                  # every client, one after another
radar costs acme                 # spend per run, by provider
```

Output: `data/<slug>/runs/<run_id>/` holds `report.md`, `result.json`, raw `answers.jsonl`,
`ai_rows.jsonl`, `serp.jsonl` and the engines' full responses in `raw.jsonl`. Use `report.md` as input to the seo-client-audit skill for the
full client write-up.

## Adding a client

Copy `clients/example/` to `clients/<slug>/`, set `slug` to the folder name, and fill in the domain,
aliases, competitors, markets (DataForSEO location codes), keywords and 20-50 buyer prompts.
For Search Console, the client adds the service-account email as a restricted user on their property.

## Rules built in

- **Client separation:** each client's config, raw data, reports and costs live only under
  `clients/<slug>/` and `data/<slug>/`. Runs never read another client's folder. Slugs are validated.
- **Cost visibility:** every API call is logged with client, run, provider and USD. DataForSEO and
  Perplexity costs are exact (returned by the API). OpenAI and Gemini costs are estimates from token counts and the prices in
  `settings.yaml`; check those against provider pricing pages. Mock runs log to `costs.mock.jsonl`.
- **Cheap hosting:** Phase 1 runs from a laptop or a small VM with the CLI. Phase 2 can add a weekly
  scheduled run (cron or GitHub Actions) and a simple dashboard.

## Status

The pipeline, scoring, report and cost log are tested end to end with mock data (`pytest`).
Checked against live responses: Perplexity and Search Console (2026-12-29). Not yet: OpenAI, Gemini
and DataForSEO, which follow the providers' documented response shapes.
