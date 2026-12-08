from __future__ import annotations
from difflib import get_close_matches
from linguistics.tokenizer import tokenize
from linguistics.wordlist import build_verified_words, normalize_form

def check_text(text: str, *, max_suggestions: int = 3) -> dict:
    """Absence from the verified lexicon means unknown, never automatically wrong."""
    words = build_verified_words()
    keys = {normalize_form(word): word for word in words}
    results = []
    for token in tokenize(text):
        key = normalize_form(token["text"])
        if key in keys:
            status, suggestions = "recognized", []
        else:
            status, suggestions = "unknown", []
            if len(key) >= 3 and max_suggestions:
                candidates = get_close_matches(key, list(keys), n=max_suggestions, cutoff=0.72)
                suggestions = [keys[candidate] for candidate in candidates]
        results.append({
            "surface": token["text"], "normalized": token["normalized"],
            "start": token["start"], "end": token["end"],
            "status": status, "suggestions": suggestions,
        })
    return {
        "language": "kha", "authority": "verified_lexicon",
        "corpus_size": len(words), "unknown_is_not_misspelled": True,
        "tokens": results,
    }
