#!/usr/bin/env python3
"""Look up Polish words, or measure how much of a book the dictionary covers.

    python3 tools/lookup.py word psa zrobiony wiedźminowi
    python3 tools/lookup.py coverage ~/Downloads/book.epub [--top 50]
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pldict  # noqa: E402


def cmd_word(conn, words):
    for w in words:
        res = pldict.resolve(conn, w)
        print(f"\n=== {w}")
        if not res:
            print("  (not found)")
        for ent, how, src in res:
            head = f"  {ent['lemma']} [{ent['pos']}]"
            if ent.get("gender"):
                head += " " + pldict.GENDER_LABELS.get(ent["gender"], ent["gender"])
            if ent.get("aspect"):
                head += " " + pldict.ASPECT_LABELS.get(ent["aspect"], ent["aspect"])
                if ent.get("aspect_pair"):
                    head += f" (pair: {ent['aspect_pair']})"
            if how is not None:
                head += f"   ← {how or 'form'}"
            print(head + f"   <{src}>")
            if ent.get("translations_en"):
                print(f"     EN: {', '.join(ent['translations_en'])}")
            for s in ent.get("senses", [])[:4]:
                lab = f" ({', '.join(s['labels'])})" if s.get("labels") else ""
                text, is_pl = pldict.sense_text(s)
                print(f"     - {'[PL] ' if is_pl else ''}{text}{lab}")


def cmd_coverage(conn, path, top):
    known = pldict.known_forms(conn)
    words = [w.lower() for w in pldict.tokenize(pldict.read_text(path), known)]
    counts = Counter(words)
    hit = sum(c for w, c in counts.items() if w in known)
    missing = Counter({w: c for w, c in counts.items() if w not in known})
    print(f"{Path(path).name}: {len(words):,} words, {len(counts):,} distinct")
    print(f"Covered: {hit/len(words):.1%} of words, "
          f"{1 - len(missing)/len(counts):.1%} of distinct forms")
    print(f"Missing: {len(missing):,} distinct forms. Most frequent:")
    print("  " + ", ".join(f"{w} ({c})" for w, c in missing.most_common(top)))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("word"); a.add_argument("words", nargs="+")
    b = sub.add_parser("coverage"); b.add_argument("file"); b.add_argument("--top", type=int, default=50)
    args = ap.parse_args()
    conn = pldict.connect()
    if args.cmd == "word":
        cmd_word(conn, args.words)
    else:
        cmd_coverage(conn, args.file, args.top)


if __name__ == "__main__":
    main()
