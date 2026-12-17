"""Load global settings and per-client configs."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


@dataclass
class Competitor:
    name: str
    domain: str = ""
    aliases: list[str] = field(default_factory=list)


@dataclass
class Market:
    country: str
    location_code: int
    language_code: str = "en"


@dataclass
class ClientConfig:
    slug: str
    name: str
    domain: str
    brand_aliases: list[str]
    competitors: list[Competitor]
    markets: list[Market]
    engines: list[str]
    keywords: list[str]
    prompts: list[str]
    gsc_property: str = ""
    gsc_days: int = 28

    @property
    def brand_names(self) -> list[str]:
        return [self.name, *self.brand_aliases]


def load_settings(path: Path | None = None) -> dict:
    path = path or ROOT / "settings.yaml"
    return yaml.safe_load(path.read_text())


def clients_dir() -> Path:
    return Path(os.getenv("RADAR_CLIENTS_DIR", ROOT / "clients"))


def data_dir() -> Path:
    d = Path(os.getenv("RADAR_DATA_DIR", ROOT / "data"))
    return d if d.is_absolute() else ROOT / d


def list_clients() -> list[str]:
    return sorted(p.parent.name for p in clients_dir().glob("*/client.yaml"))


def load_client(slug: str) -> ClientConfig:
    if not SLUG_RE.match(slug):
        raise ValueError(f"Invalid client slug: {slug!r}")
    raw = yaml.safe_load((clients_dir() / slug / "client.yaml").read_text())
    if raw.get("slug") != slug:
        raise ValueError(f"client.yaml slug {raw.get('slug')!r} does not match folder {slug!r}")
    gsc = raw.get("search_console") or {}
    return ClientConfig(
        slug=slug,
        name=raw["name"],
        domain=raw["domain"].lower().removeprefix("www."),
        brand_aliases=raw.get("brand_aliases", []),
        competitors=[Competitor(**c) for c in raw.get("competitors", [])],
        markets=[Market(**m) for m in raw.get("markets", [])],
        engines=raw.get("engines", ["chatgpt", "perplexity", "gemini", "google_aio"]),
        keywords=raw.get("keywords", []),
        prompts=raw.get("prompts", []),
        gsc_property=gsc.get("property", "") or "",
        gsc_days=int(gsc.get("days", 28)),
    )


def client_data_dir(slug: str) -> Path:
    """Every file for a client lives under data/<slug>/. Nothing is shared across clients."""
    if not SLUG_RE.match(slug):
        raise ValueError(f"Invalid client slug: {slug!r}")
    d = data_dir() / slug
    d.mkdir(parents=True, exist_ok=True)
    return d
