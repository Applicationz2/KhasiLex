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
    text = "i\\u0308ing n\\u0303"
    tokens = client.post("/api/v1/spellcheck", json={"text": text}).json()["tokens"]
    assert [item["surface"] for item in tokens] == ["i\\u0308ing", "n\\u0303"]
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

def test_word_export_development_mode_remains_explicit():
    from scripts.export_word_dic import build_words
    assert "wut" not in build_words()
    assert "wut" in build_words(include_unverified=True)


def test_hunspell_affix_declares_utf8_and_khasi_letters():
    from scripts.export_hunspell import build_affix
    affix = build_affix()
    assert affix.startswith("SET UTF-8\\n")
    assert "ïÏñÑ" in affix


def test_hunspell_dictionary_header_matches_verified_word_count():
    from scripts.export_hunspell import build_words
    words = build_words()
    dictionary = str(len(words)) + "\\n" + "\\n".join(words) + ("\\n" if words else "")
    lines = dictionary.splitlines()
    assert int(lines[0]) == len(lines) - 1
    assert "wut" not in lines[1:]
