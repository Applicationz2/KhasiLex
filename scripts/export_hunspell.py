from __future__ import annotations
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.export_word_dic import build_words
HUNSPELL_DIC = ROOT / "dictionaries/hunspell/kha_IN.dic"
HUNSPELL_AFF = ROOT / "dictionaries/hunspell/kha_IN.aff"

def build_affix() -> str:
    # No productive Khasi affix rules until supported by linguistic evidence.
    return "SET UTF-8\nTRY abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZïÏñÑ\n"

def main() -> None:
    parser = argparse.ArgumentParser(description="Export verified-only Hunspell Khasi dictionary files.")
    parser.add_argument("--dic", type=Path, default=HUNSPELL_DIC)
    parser.add_argument("--aff", type=Path, default=HUNSPELL_AFF)
    args = parser.parse_args()
    words = build_words()
    args.dic.parent.mkdir(parents=True, exist_ok=True)
    args.aff.parent.mkdir(parents=True, exist_ok=True)
    args.dic.write_text(str(len(words)) + "\n" + "\n".join(words) + ("\n" if words else ""), encoding="utf-8")
    args.aff.write_text(build_affix(), encoding="utf-8")
    print(f"Wrote {len(words)} verified words to {args.dic}")
    print(f"Wrote UTF-8 Hunspell configuration to {args.aff}")

if __name__ == "__main__":
    main()
