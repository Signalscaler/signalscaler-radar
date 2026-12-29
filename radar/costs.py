"""Per-client, per-run API cost log (append-only JSONL)."""
from __future__ import annotations

import json
import threading
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


class CostLog:
    def __init__(self, client_slug: str, run_id: str, path: Path):
        self.client_slug = client_slug
        self.run_id = run_id
        self.path = path
        self.entries: list[dict] = []
        self._lock = threading.Lock()

    def add(self, provider: str, operation: str, usd: float, *, estimated: bool, **meta) -> None:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "client": self.client_slug,
            "run_id": self.run_id,
            "provider": provider,
            "operation": operation,
            "usd": round(float(usd), 6),
            "estimated": estimated,
            **meta,
        }
        with self._lock:
            self.entries.append(entry)
            with self.path.open("a") as f:
                f.write(json.dumps(entry) + "\n")

    def summary(self) -> dict:
        by_provider: dict[str, float] = defaultdict(float)
        for e in self.entries:
            by_provider[e["provider"]] += e["usd"]
        return {
            "total_usd": round(sum(by_provider.values()), 4),
            "by_provider": {k: round(v, 4) for k, v in sorted(by_provider.items())},
            "calls": len(self.entries),
            "has_estimates": any(e["estimated"] for e in self.entries),
        }


def token_cost(cfg: dict, input_tokens: int, output_tokens: int, searches: int = 0) -> float:
    return (
        input_tokens / 1e6 * cfg.get("price_per_1m_input", 0)
        + output_tokens / 1e6 * cfg.get("price_per_1m_output", 0)
        + searches * cfg.get("price_per_search", 0)
        + cfg.get("price_per_call", 0)
    )
