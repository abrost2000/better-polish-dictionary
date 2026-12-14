#!/usr/bin/env python3
"""Suggest links for archaic/dialect forms built from known words.

Polish (especially older or stylised Polish, e.g. Sapkowski) attaches personal endings to
almost any word, and dialect speech shortens 1st-person-plural verbs:

    jakem = jak + -em (I)            strasznieście = strasznie + -ście (you pl.)
    gdzieżeś = gdzież + -eś (you)    cóżeście = cóż + -eście (you pl.)
    pójdziem = pójdziemy (dialect)   ucieklim = uciekliśmy (dialect)

Reads build/gaps-<book>.json, prints suggested lines for generated/<book>.forms.tsv:

    python3 processing/clitics.py "build/gaps-Book.json" > /tmp/suggest.tsv

Review the suggestions before adding them (a few will be wrong).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pldict  # noqa: E402

PERSONAL = [  # (ending, meaning) — longest first
    ("eście", "you (pl.)"), ("eśmy", "we"), ("ście", "you (pl.)"), ("śmy", "we"),
    ("em", "I"), ("eś", "you"), ("m", "I"), ("ś", "you"),
]
PARTICLES = [("że", "emphatic -że"), ("ż", "emphatic -ż"), ("li", "question particle -li"),
             ("by", "conditional by")]


POS_ORDER = ["adverb", "adjective", "pronoun", "particle", "conjunction", "verb",
             "interjection", "preposition", "numeral", "noun", "proper_noun"]


def lemmas_of(conn, form):
    """[(lemma display, pos)] for a known surface form; common words before names."""
    out = []
    for lemma, pos in conn.execute("SELECT lemma, pos FROM entries WHERE lemma_lc=?", (form,)):
        out.append((lemma, pos))
    for ll, pos in conn.execute("SELECT lemma_lc, pos FROM inflections WHERE form=?", (form,)):
        for lemma, epos in conn.execute("SELECT lemma, pos FROM entries WHERE lemma_lc=?", (ll,)):
            if pldict.pos_compatible(pos, epos) and (lemma, epos) not in out:
                out.append((lemma, epos))
    rank = {p: i for i, p in enumerate(POS_ORDER)}
    return sorted(out, key=lambda x: rank.get(x[1], 50))


def is_headword(conn, form):
    return conn.execute("SELECT 1 FROM entries WHERE lemma_lc=? AND pos!='proper_noun'",
                        (form,)).fetchone() is not None


def suggest(conn, known, form):
    # dialect 1st person plural: obaczym = obaczymy, pójdziem = pójdziemy
    if form.endswith(("im", "ym", "em")) and form + "y" in known:
        for lemma, pos in lemmas_of(conn, form + "y")[:1]:
            return (lemma, pos, f"dialectal 1st person pl. (= {form}y)")
    # dialect past 1st person plural: ucieklim = uciekliśmy
    if form.endswith(("lim", "łym")):
        full = form[:-1] + "śmy"
        if full in known:
            for lemma, pos in lemmas_of(conn, full)[:1]:
                return (lemma, pos, f"dialectal past 1st person pl. (= {full})")
    # every way to split off a personal ending or particle; best split wins
    cands = []
    for end, who in PERSONAL:
        if form.endswith(end) and len(form) > len(end) + 1:
            base = form[:-len(end)]
            if base in known:
                cands.append((base, f"-{end} (archaic personal ending: {who})"))
    for end, what in PARTICLES:
        if form.endswith(end) and len(form) > len(end) + 1:
            base = form[:-len(end)]
            if base in known:
                cands.append((base, what))
            for pend, who in PERSONAL:     # base + personal ending + particle
                if base.endswith(pend) and base[:-len(pend)] in known:
                    cands.append((base[:-len(pend)], f"-{pend} + {what}"))
    # prefer a base that is a headword itself (ale, strasznie), then the longer base
    cands.sort(key=lambda c: (not is_headword(conn, c[0]), -len(c[0])))
    for base, what in cands:
        lem = [l for l in lemmas_of(conn, base) if l[1] != "proper_noun"]
        if lem:
            return (lem[0][0], lem[0][1], f"{base} + {what}")
    return None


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
        s = suggest(conn, known, form)
        if s:
            print(f"{form}\t{s[0]}\t{s[1]}\t{s[2]}")


if __name__ == "__main__":
    main()
