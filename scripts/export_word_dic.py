from __future__ import annotations
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from linguistics.wordlist import build_verified_words
OUT = ROOT / "dictionaries/microsoft-word/Khasi.dic"

def build_words(include_unverified: bool = False, src: Path | None = None) -> list[str]:
    return build_verified_words(include_unverified=include_unverified) if src is None else build_verified_words(src=src, include_unverified=include_unverified)

def main() -> None:
    parser = argparse.ArgumentParser(description="Export a verified-only Microsoft Word Khasi word list.")
    parser.add_argument("--include-unverified", action="store_true", help="Development-only: include pending/reviewed forms.")
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    words = build_words(include_unverified=args.include_unverified)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(words) + ("\n" if words else ""), encoding="utf-8")
    mode = "all review states (development only)" if args.include_unverified else "verified-only"
    print(f"Wrote {len(words)} single-token words ({mode}) to {args.output}")

if __name__ == "__main__":
    main()
