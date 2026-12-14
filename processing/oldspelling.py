#!/usr/bin/env python3
"""Suggest links for pre-1936 Polish spellings (quotations, old prints, stylised prose).

Applies the usual historical spelling differences in reverse and keeps the result if it
is a known word form:

    oekonomiey → ekonomii-type forms     y after a vowel = j    (nayniebezpiecznieyszey)
    tradycyi → tradycji                   -cyi/-cye = -cji/-cje
    opinji → opinii                       -nji = -nii
    publicznem → publicznym               old -em/-emi adjective endings
    xiądz → ksiądz                        x = ks
    obywatelów → obywateli                old genitive plural

Reads build/gaps-<book>.json, prints suggested lines for generated/<book>.forms.tsv:

    python3 processing/oldspelling.py "build/gaps-Book.json"

Review the suggestions before adding them.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pldict  # noqa: E402
from clitics import lemmas_of  # noqa: E402

VOWELS = "aeiouyąęó"
RULES = [  # (name, function)
    ("y→j after vowel", lambda w: re.sub(rf"(?<=[{VOWELS}])y", "j", w)),
    ("-cyi/-cye → -cji/-cje", lambda w: re.sub(r"(?<=[csztrdl])y(?=[aeiouąęi])", "j", w)),
    ("ji → ii", lambda w: re.sub(rf"(?<=[^{VOWELS}])ji", "ii", w)),
    ("oe → e", lambda w: w.replace("oe", "e")),
    ("x → ks", lambda w: w.replace("x", "ks")),
    ("-iey → -ii", lambda w: re.sub(r"iey$", "ii", w)),
    ("-iem → -im", lambda w: re.sub(r"iem$", "im", w)),
    ("-em → -ym", lambda w: re.sub(r"(?<=[^i])em$", "ym", w)),
    ("-iemi → -imi", lambda w: re.sub(r"iemi$", "imi", w)),
    ("-emi → -ymi", lambda w: re.sub(r"(?<=[^i])emi$", "ymi", w)),
    ("-ów → -i (gen. pl.)", lambda w: re.sub(r"(?<=[lj])ów$", "i", w)),
    ("-ódz → -óc", lambda w: re.sub(r"ódz$", "óc", w)),
    ("nsk → ńsk", lambda w: w.replace("nsk", "ńsk")),
]


def variants(word, depth=3):
    """All spellings reachable by applying up to `depth` rules (closest first)."""
    seen = {word: 0}
    frontier = [word]
    for d in range(1, depth + 1):
        nxt = []
        for w in frontier:
            for _, rule in RULES:
                v = rule(w)
                if v not in seen:
                    seen[v] = d
                    nxt.append(v)
        frontier = nxt
    return sorted((d, v) for v, d in seen.items() if d > 0)


def main():
    gaps = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    conn = pldict.connect()
    known = pldict.known_forms(conn)
    seen = set()
    for item in gaps["name"] + gaps["unknown"]:
        form = item["form"]
        if form in seen or "-" in form:
            continue
        seen.add(form)
        for _, v in variants(form):
            if v in known:
                lem = [l for l in lemmas_of(conn, v) if l[1] != "proper_noun"]
                if lem:
                    print(f"{form}\t{lem[0][0]}\t{lem[0][1]}\told spelling (= {v})")
                    break


if __name__ == "__main__":
    main()
