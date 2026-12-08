from fastapi.testclient import TestClient
from api.main import app
client = TestClient(app)

def test_spellcheck_recognizes_verified_word():
    data = client.post("/api/v1/spellcheck", json={"text": "ïing"}).json()
    assert data["authority"] == "verified_lexicon"
    assert data["unknown_is_not_misspelled"] is True
    assert data["tokens"][0]["status"] == "recognized"

def test_unknown_word_is_not_labelled_misspelled():
    token = client.post("/api/v1/spellcheck", json={"text": "xylophonex"}).json()["tokens"][0]
    assert token["status"] == "unknown"
    assert "misspelled" not in token["status"]

def test_spellcheck_preserves_unicode_surface_and_offsets():
    text = "i\u0308ing n\u0303"
    tokens = client.post("/api/v1/spellcheck", json={"text": text}).json()["tokens"]
    assert [item["surface"] for item in tokens] == ["i\u0308ing", "n\u0303"]
    assert text[tokens[0]["start"]:tokens[0]["end"]] == tokens[0]["surface"]
    assert tokens[0]["normalized"] == "ïing"

def test_spellcheck_uses_verified_only_corpus_in_production(monkeypatch):
    monkeypatch.setenv("KHASILEX_ENV", "production")
    data = client.post("/api/v1/spellcheck", json={"text": "ïing"}).json()
    assert data["corpus_size"] >= 100

def test_word_export_defaults_to_verified_only():
    from scripts.export_word_dic import build_words
    words = build_words()
    assert "ïing" in words
    assert "bam" in words
    assert "wut" not in words
