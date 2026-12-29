"""Command line: radar run <client> | radar run --all | radar list | radar costs <client>."""
from __future__ import annotations

import argparse
import json
import logging
from collections import defaultdict

from dotenv import load_dotenv

from .config import client_data_dir, list_clients, load_client


def main(argv=None):
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(prog="radar")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a client (or --all)")
    r.add_argument("client", nargs="?")
    r.add_argument("--all", action="store_true")
    r.add_argument("--mock", action="store_true", help="fake API responses, no keys or spend")
    r.add_argument("--max-prompts", type=int)
    r.add_argument("--skip-gsc", action="store_true")
    sub.add_parser("list", help="list configured clients")
    sub.add_parser("gsc-sites", help="Search Console properties the service account can read")
    c = sub.add_parser("costs", help="API spend per run for a client")
    c.add_argument("client")
    a = ap.parse_args(argv)

    if a.cmd == "list":
        print("\n".join(list_clients()))
    elif a.cmd == "run":
        from .runner import run_client
        slugs = list_clients() if a.all else [a.client]
        if not slugs or slugs == [None]:
            ap.error("give a client slug or --all")
        for slug in slugs:  # each client runs in isolation
            res = run_client(load_client(slug), use_mock=a.mock, max_prompts=a.max_prompts, skip_gsc=a.skip_gsc)
            print(f"{slug}: score {res['score']} · cost ${res['cost']['total_usd']} · {res['run_dir']}/report.md")
    elif a.cmd == "gsc-sites":
        from .gsc import list_sites
        for s in list_sites():
            print(f"{s['siteUrl']}  ({s['permissionLevel']})")
    elif a.cmd == "costs":
        path = client_data_dir(load_client(a.client).slug) / "costs.jsonl"
        runs = defaultdict(lambda: defaultdict(float))
        if path.exists():
            for line in path.read_text().splitlines():
                e = json.loads(line)
                runs[e["run_id"]][e["provider"]] += e["usd"]
        for run_id, prov in sorted(runs.items()):
            print(f"{run_id}  ${sum(prov.values()):.4f}  " + "  ".join(f"{k}=${v:.4f}" for k, v in prov.items()))


if __name__ == "__main__":
    main()
