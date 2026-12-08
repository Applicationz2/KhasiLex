from __future__ import annotations
import csv
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "data/master/khasi_lexicon.csv"

def normalize_form(value: str) -> str:
    return unicodedata.normalize("NFC", (value or "").strip()).casefold()

def build_verified_words(src: Path = DEFAULT_SOURCE, include_unverified: bool = False) -> list[str]:
    """Return deterministic single-token forms; include review states only on explicit request."""
    by_key: dict[str, str] = {}
    with src.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if not include_unverified and row.get("verification_status") != "verified":
                continue
            for field in ("headword", "variants", "inflections", "base_form"):
                value = row.get(field) or ""
                parts = value.split("|") if field in {"variants", "inflections"} else [value]
                for candidate in parts:
                    surface = unicodedata.normalize("NFC", candidate.strip())
                    if not surface or any(ch.isspace() for ch in surface):
                        continue
                    key = normalize_form(surface)
                    if key:
                        by_key.setdefault(key, surface)
    return sorted(by_key.values(), key=lambda value: (normalize_form(value), value))
