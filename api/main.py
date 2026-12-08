from pathlib import Path
import csv
import os
import re
from typing import Literal
import unicodedata

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from api.corpus import corpus_stats, filter_entries
from api.multilingual import resolve_equivalent, is_bcp47_like
from api.runtime import docs_enabled, environment, is_production, production_guard
from linguistics.phrase_matcher import match_phrases
from linguistics.tokenizer import tokenize, detect_adjacent_reduplication
from linguistics.spellcheck import check_text

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data/master/khasi_lexicon.csv"

app = FastAPI(
    title="KhasiLex API",
    version="0.4.0",
    description="Professional Khasi lexicon, authoritative corpus, phrase, reduplication, spell-checking and NLP API",
    docs_url="/docs" if docs_enabled() else None,
    redoc_url="/redoc" if docs_enabled() else None,
    openapi_url="/openapi.json" if docs_enabled() else None,
)

app.middleware("http")(production_guard)


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", (text or "").strip())


def load_entries():
    with CSV_PATH.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def public_entries():
    rows = load_entries()
    if is_production():
        return [row for row in rows if row.get("verification_status") == "verified"]
    return rows


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "KhasiLex",
        "version": "0.4.0",
        "language": "kha",
        "script": "Latn",
        "environment": environment(),
    }


@app.get("/ready")
def readiness():
    try:
        rows = load_entries()
    except (OSError, csv.Error, UnicodeError) as exc:
        raise HTTPException(status_code=503, detail="Lexicon data unavailable") from exc
    return {
        "status": "ready",
        "service": "KhasiLex",
        "entries_loaded": len(rows),
        "authoritative_entries": sum(
            1 for row in rows if row.get("verification_status") == "verified"
        ),
    }


def _matches_word(entry: dict[str, str], word: str, part_of_speech: str | None) -> bool:
    if normalize(entry.get("headword", "")).casefold() != normalize(word).casefold():
        return False
    if part_of_speech is None:
        return True
    return normalize(entry.get("part_of_speech", "")).casefold() == normalize(part_of_speech).casefold()


@app.get("/api/v1/words/{word}")
def get_word(
    word: str,
    part_of_speech: str | None = Query(default=None, max_length=64),
):
    """Development lookup; in production it becomes verified-only.

    Homographs may coexist as separate lexical rows. Supply part_of_speech to
    select a specific row while preserving the legacy first-match behaviour
    when no POS filter is provided.
    """
    for entry in public_entries():
        if _matches_word(entry, word, part_of_speech):
            return entry
    if is_production():
        raise HTTPException(status_code=404, detail="No verified lexical entry found")
    raise HTTPException(status_code=404, detail="Lexical entry not found")


@app.get("/api/v1/authoritative/words/{word}")
def get_authoritative_word(
    word: str,
    part_of_speech: str | None = Query(default=None, max_length=64),
):
    """Production-safe lookup: only human-verified Khasi entries are returned."""
    for entry in load_entries():
        if entry.get("verification_status") != "verified":
            continue
        if _matches_word(entry, word, part_of_speech):
            return entry
    raise HTTPException(status_code=404, detail="No verified lexical entry found")


@app.get("/api/v1/corpus/stats")
def get_corpus_stats():
    return corpus_stats()


@app.get("/api/v1/corpus/entries")
def get_corpus_entries(
    status: str = Query(default="verified"),
    entry_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
):
    if is_production() and status != "verified":
        raise HTTPException(
            status_code=403,
            detail="Production corpus access is restricted to verified entries",
        )
    try:
        results = filter_entries(status=status, entry_type=entry_type, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "status": status,
        "entry_type": entry_type,
        "count": len(results),
        "results": results,
    }


@app.get("/api/v1/reduplications")
def reduplications(q: str = Query(default="", max_length=128)):
    target = normalize(q).casefold()
    entries = [e for e in public_entries() if e.get("entry_type") == "reduplication"]
    if target:
        entries = [e for e in entries if target in normalize(e["headword"]).casefold()]
    return {"count": len(entries), "results": entries}


def _search_rank(value: str, query: str) -> int | None:
    value = normalize(value).casefold()
    if value == query:
        return 0
    if query in [part.strip() for part in value.split(";")]:
        return 0
    if re.search(r"(?<!\w)" + re.escape(query) + r"(?!\w)", value):
        return 1
    if value.startswith(query):
        return 2
    if query in value:
        return 3
    return None


@app.get("/api/v1/search")
def search(
    q: str = Query(min_length=1, max_length=128),
    limit: int = Query(default=20, ge=1, le=100),
    direction: Literal["all", "kha-en", "en-kha"] = "all",
    part_of_speech: str | None = Query(default=None, max_length=64),
):
    query = normalize(q).casefold()
    if not query:
        raise HTTPException(status_code=422, detail="Search query must not be blank")
    khasi_fields = ("headword", "lemma", "base_form", "synonyms", "variants")
    fields = {
        "all": khasi_fields + ("definition_kha", "definition_en"),
        "kha-en": khasi_fields,
        "en-kha": ("definition_en",),
    }[direction]
    ranked = []
    for entry in public_entries():
        if part_of_speech is not None and normalize(entry.get("part_of_speech", "")).casefold() != normalize(part_of_speech).casefold():
            continue
        scores = [_search_rank(entry.get(field, ""), query) for field in fields]
        matches = [score for score in scores if score is not None]
        if matches:
            ranked.append((min(matches), entry))
    ranked.sort(key=lambda item: (item[0], normalize(item[1]["headword"]).casefold(), item[1]["id"]))
    results = [entry for _, entry in ranked[:limit]]
    return {"query": q, "count": len(results), "results": results}


class TextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


@app.post("/api/v1/analyze")
def analyze(req: TextRequest):
    phrase_matches = match_phrases(req.text)
    if is_production():
        phrase_matches = [
            match for match in phrase_matches
            if match.get("verification_status") == "verified"
        ]
    return {
        "language": "kha",
        "normalized": normalize(req.text),
        "tokens": tokenize(req.text),
        "reduplications": detect_adjacent_reduplication(req.text),
        "lexicalized_phrase_matches": phrase_matches,
    }


@app.post("/api/v1/spellcheck")
def spellcheck_api(req: TextRequest):
    """Classify words against verified Khasi data; unknown does not mean misspelled."""
    return check_text(req.text)


@app.post("/api/v1/normalize")
def normalize_api(req: TextRequest):
    return {"original": req.text, "normalized": normalize(req.text)}


CONFIDENCE_CLASSES = [
    "verified",
    "high_confidence_ai_assisted",
    "ai_assisted",
    "low_resource",
    "historical_or_uncertain",
    "needs_human_review",
]


class ResolveRequest(BaseModel):
    source_language: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=5000)
    context: str = Field(default="", max_length=10000)
    require_verified: bool = True


@app.post("/api/v2/resolve-to-khasi")
def resolve_to_khasi(req: ResolveRequest):
    if is_production() and not req.require_verified:
        raise HTTPException(
            status_code=403,
            detail="Production resolution requires verified Khasi data",
        )
    return resolve_equivalent(
        req.source_language,
        req.text,
        req.context,
        True if is_production() else req.require_verified,
    )


@app.get("/api/v2/language-tag/check")
def language_tag_check(tag: str = Query(min_length=1, max_length=64)):
    return {"tag": tag, "accepted_syntax": is_bcp47_like(tag)}


@app.get("/api/v2/capabilities")
def capabilities():
    return {
        "language": "kha",
        "version": "0.4.0",
        "environment": environment(),
        "authoritative_default": is_production(),
        "architecture": "sense/concept based multilingual lexicon with authoritative corpus gates",
        "accepts": "BCP47-style source language tags",
        "universal_translation_guarantee": False,
        "language_support_policy": (
            "Language coverage is resource-driven. KhasiLex can support any language "
            "with sufficient linguistic identification, data, models, or reviewed mappings, "
            "but does not guarantee translation for every known or undocumented language."
        ),
        "authority_model": {
            "authoritative_layer": "human-reviewed KhasiLex lexical data",
            "ai_layer": "candidate, ranking, analysis, disambiguation and translation assistance",
            "ai_can_self_verify": False,
        },
        "confidence_classes": CONFIDENCE_CLASSES,
        "translation_route_provenance_required": True,
        "features": [
            "word lookup",
            "verified-only production lookup",
            "corpus quality statistics",
            "multiword expressions",
            "reduplication",
            "sense disambiguation hooks",
            "grammar profiles",
            "pronunciation schema",
            "multilingual equivalents",
            "AI-assisted candidate generation with mandatory human verification",
            "translation-route provenance",
            "confidence/authority classes",
        ],
        "safety_policy": (
            "No ambiguous translation is silently guessed; no AI-generated or unreviewed "
            "entry is presented as authoritative."
        ),
    }
