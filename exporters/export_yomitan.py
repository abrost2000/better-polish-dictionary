#!/usr/bin/env python3
"""Export dictionary.db to a Yomitan dictionary (build/Polish-English-yomitan.zip).

Lemma entries carry the full definition. Every inflected form is a small
"deinflection" entry pointing at its lemma, so Yomitan shows e.g.
  psa  →  pies  « gen./acc. sg. »  + the full entry for pies.

    python3 exporters/export_yomitan.py
"""
import json
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pldict  # noqa: E402

OUT = pldict.ROOT / "build" / "Polish-English-yomitan.zip"
DICT_TITLE = "Polish-English"
TERMS_PER_BANK = 20_000

POS_TAGS = {  # name, category, notes, order
    "noun": ("noun", "partOfSpeech", "noun"),
    "proper_noun": ("name", "partOfSpeech", "proper noun"),
    "verb": ("verb", "partOfSpeech", "verb"),
    "adjective": ("adj", "partOfSpeech", "adjective"),
    "adverb": ("adv", "partOfSpeech", "adverb"),
    "pronoun": ("pron", "partOfSpeech", "pronoun"),
    "preposition": ("prep", "partOfSpeech", "preposition"),
    "conjunction": ("conj", "partOfSpeech", "conjunction"),
    "interjection": ("intj", "partOfSpeech", "interjection"),
    "numeral": ("num", "partOfSpeech", "numeral"),
    "particle": ("part", "partOfSpeech", "particle"),
    "determiner": ("det", "partOfSpeech", "determiner"),
    "abbreviation": ("abbr", "partOfSpeech", "abbreviation"),
    "phrase": ("phr", "partOfSpeech", "phrase"),
    "proverb": ("prov", "partOfSpeech", "proverb"),
}
EXTRA_TAGS = [
    ["m. pers.", "grammar", 0, "masculine personal (męskoosobowy)", 0],
    ["m. anim.", "grammar", 0, "masculine animate (męskozwierzęcy)", 0],
    ["m. inan.", "grammar", 0, "masculine inanimate (męskorzeczowy)", 0],
    ["f.", "grammar", 0, "feminine", 0],
    ["n.", "grammar", 0, "neuter", 0],
    ["pl. only", "grammar", 0, "plural only (plurale tantum)", 0],
    ["impf.", "grammar", 0, "imperfective aspect", 0],
    ["pf.", "grammar", 0, "perfective aspect", 0],
    ["impf./pf.", "grammar", 0, "biaspectual", 0],
    ["AI", "source", 0, "entry written by Claude during gap-filling — double-check", 0],
    ["PL", "source", 0, "Polish definition from Wikisłownik (no English source available)", 0],
]


def small(text, style=None):
    node = {"tag": "span", "style": {"fontSize": "0.85em"}, "content": text}
    if style:
        node["style"].update(style)
    return node


def structured(ent, source):
    """Yomitan structured-content for one entry."""
    content = []
    head = []
    if ent.get("aspect_pair"):
        head.append(f"aspect pair: {ent['aspect_pair']}")
    if ent.get("pronunciation"):
        head.append(ent["pronunciation"])
    if head:
        content.append({"tag": "div", "content": small(" · ".join(head), {"color": "#888"})})

    if ent.get("translations_en"):
        content.append({"tag": "div", "content": [small("EN ", {"fontWeight": "bold"}),
                                                  ", ".join(ent["translations_en"])]})
    items = []
    for s in ent.get("senses", []):
        li = []
        text, is_pl = pldict.sense_text(s)
        if is_pl:
            li.append(small("PL ", {"fontWeight": "bold", "color": "#a33"}))
        if s.get("labels"):
            li.append(small(f"({', '.join(s['labels'])}) ", {"fontStyle": "italic"}))
        li.append(text)
        for ex in s.get("examples", [])[:2]:
            li.append({"tag": "div", "content": small(
                [{"tag": "span", "style": {"fontStyle": "italic"}, "content": ex["pl"]},
                 f" — {ex['en']}" if ex.get("en") else ""], {"color": "#666"})})
        items.append({"tag": "li", "content": li})
    if items:
        content.append({"tag": "ol", "content": items})

    for ex in ent.get("tatoeba", []):
        content.append({"tag": "div", "content": small(
            [{"tag": "span", "style": {"fontStyle": "italic"}, "content": ex["pl"]},
             f" — {ex['en']}"], {"color": "#666"})})
    if ent.get("notes"):
        content.append({"tag": "div", "content": small(ent["notes"], {"color": "#666"})})
    if ent.get("etymology"):
        content.append({"tag": "div", "content": small("Etymology: " + ent["etymology"],
                                                        {"color": "#999"})})
    return [{"type": "structured-content", "content": content}]


def main():
    t0 = time.time()
    conn = pldict.connect()
    terms = []
    seq = 0
    lemma_display = defaultdict(list)   # lemma_lc -> [(display lemma, pos)]

    for lemma, lemma_lc, pos, js, source in conn.execute(
            "SELECT lemma, lemma_lc, pos, entry_json, source FROM entries ORDER BY lemma_lc"):
        ent = json.loads(js)
        if not ent.get("senses"):
            continue
        seq += 1
        tags = [POS_TAGS.get(pos, (pos,))[0]]
        if ent.get("gender"):
            tags.append(pldict.GENDER_LABELS[ent["gender"]])
        if ent.get("aspect"):
            tags.append(pldict.ASPECT_LABELS[ent["aspect"]])
        if source == "claude":
            tags.append("AI")
        elif source == "wikislownik":
            tags.append("PL")
        score = -2 if pos == "proper_noun" else 0
        terms.append([lemma, "", " ".join(tags), "", score, structured(ent, source), seq, ""])
        lemma_display[lemma_lc].append((lemma, pos))

    n_lemmas = len(terms)
    n_forms = 0
    for form, lemma_lc, pos, tags in conn.execute(
            "SELECT form, lemma_lc, pos, tags FROM inflections"):
        targets = lemma_display.get(lemma_lc)
        if not targets:
            continue
        desc = pldict.describe_tags(tags) or "form"
        for display, _ in {t[0]: t for t in pldict.pick_compatible(pos, targets, key=lambda t: t[1])}.values():
            if display == form:
                continue
            terms.append([form, "", "", "", -1, [[display, [desc]]], 0, ""])
            n_forms += 1

    OUT.parent.mkdir(exist_ok=True)
    index = {
        "title": DICT_TITLE,
        "revision": time.strftime("%Y.%m.%d"),
        "format": 3,
        "sequenced": True,
        "sourceLanguage": "pl",
        "targetLanguage": "en",
        "author": "polish_dict (built locally)",
        "description": "Polish-English dictionary with full inflection coverage.",
        "attribution": ("English Wiktionary and Wikisłownik via kaikki.org (CC BY-SA); PoliMorf / SGJP "
                        "(BSD); FreeDict pol-eng; Tatoeba (CC BY)."),
    }
    tag_bank = [[name, cat, 0, notes, 0] for name, cat, notes in POS_TAGS.values()] + EXTRA_TAGS
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("index.json", json.dumps(index, ensure_ascii=False, indent=1))
        z.writestr("tag_bank_1.json", json.dumps(tag_bank, ensure_ascii=False))
        for i in range(0, len(terms), TERMS_PER_BANK):
            z.writestr(f"term_bank_{i // TERMS_PER_BANK + 1}.json",
                       json.dumps(terms[i:i + TERMS_PER_BANK], ensure_ascii=False,
                                  separators=(",", ":")))
    mb = OUT.stat().st_size / 1e6
    print(f"{n_lemmas:,} entries + {n_forms:,} inflected forms → {OUT} ({mb:.0f} MB, "
          f"{time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
