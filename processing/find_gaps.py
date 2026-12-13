#!/usr/bin/env python3
"""Find words in a book that the dictionary can't resolve, grouped for gap-filling.

    python3 processing/find_gaps.py ~/Downloads/book.epub

Writes build/gaps-<book>.json (not tracked in git: it contains short snippets of the
book for context while writing entries) and prints a summary.

Groups:
  known_lemma  - PoliMorf knows the form and its lemma, but no entry has a definition
  name         - unknown to PoliMorf, (almost) always capitalised → probable name
  unknown      - unknown to PoliMorf, lowercase → archaic/rare/dialect word, invented
                 word, typo or OCR/hyphenation junk
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pldict  # noqa: E402
from build_dictionary import iter_polimorf  # noqa: E402

JUNK = {"bookswarez", "prv", "uk", "ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii",
        "www", "http", "https", "com", "pl", "isbn", "epub", "mobi"}


def snippet(text, word, width=60):
    m = re.search(r"(?<![^\W\d_])" + re.escape(word) + r"(?![^\W\d_])", text)
    if not m:
        return ""
    a, b = max(0, m.start() - width), min(len(text), m.end() + width)
    return re.sub(r"\s+", " ", text[a:b]).strip()


def main():
    book = Path(sys.argv[1]).expanduser()
    text = pldict.read_text(book)
    conn = pldict.connect()
    known = pldict.known_forms(conn)
    tokens = pldict.tokenize(text, known)

    counts = Counter()
    capitalised = Counter()
    for t in tokens:
        lt = t.lower()
        counts[lt] += 1
        if t[0].isupper():
            capitalised[lt] += 1
    missing = {w for w in counts if w not in known}
    # hyphenation artifacts: "wiedź-mina" where "wiedźmina" is known
    missing = {w for w in missing
               if w not in JUNK and len(w) > 1
               and not ("-" in w and w.replace("-", "") in known)}

    pm = defaultdict(set)
    for form, lemma, pos, tag, labels in iter_polimorf():
        lf = form.lower()
        if lf in missing:
            pm[lf].add((lemma, pos, tag, labels))

    known_lemma = defaultdict(lambda: {"forms": {}, "count": 0, "pos": set(), "labels": set()})
    names, unknown = [], []
    for w in sorted(missing, key=lambda w: -counts[w]):
        if w in pm:
            for lemma, pos, tag, labels in pm[w]:
                g = known_lemma[(lemma, pos)]
                g["forms"].setdefault(w, set()).add(tag)
                g["pos"].add(pos)
                if labels:
                    g["labels"].add(labels)
            for lemma, pos in {(l, p) for l, p, _, _ in pm[w]}:
                known_lemma[(lemma, pos)]["count"] += counts[w]
            continue
        item = {"form": w, "count": counts[w], "context": snippet(text, w) if counts[w] else ""}
        if capitalised[w] >= 0.9 * counts[w]:
            names.append(item)
        else:
            unknown.append(item)

    kl = []
    for (lemma, pos), g in sorted(known_lemma.items(), key=lambda kv: -kv[1]["count"]):
        first = next(iter(g["forms"]))
        kl.append({"lemma": lemma, "pos": pos, "count": g["count"],
                   "forms": {f: sorted(t) for f, t in g["forms"].items()},
                   "labels": sorted(g["labels"]), "context": snippet(text, first)})

    out = pldict.ROOT / "build" / f"gaps-{book.stem[:40]}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"known_lemma": kl, "name": names, "unknown": unknown},
                              ensure_ascii=False, indent=1))
    n_tok = len(tokens)
    for label, items in (("known_lemma", kl), ("name", names), ("unknown", unknown)):
        toks = sum(i["count"] for i in items)
        print(f"{label:12} {len(items):5} items, {toks:6} occurrences ({toks / n_tok:.2%} of words)")
    print(f"→ {out}")


if __name__ == "__main__":
    main()
