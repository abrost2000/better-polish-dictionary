#!/usr/bin/env python3
"""Generate book-independent helper entries into generated/common-*.jsonl.

Roman numerals II–XXI (centuries, regnal numbers) and the "XVII-wieczny" type
adjectives ("17th-century") with all their case forms. I, V and X are left out:
as single letters they would clutter lookups of "i" (and) and of letters.

    python3 processing/common_entries.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "generated" / "common-roman-numerals.jsonl"

ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII",
         "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI"]
ORD = {1: "st", 2: "nd", 3: "rd", 21: "st"}
ADJ_ENDINGS = {  # wieczny → form, description
    "wieczny": "nom. sg. masc.", "wieczna": "nom. sg. fem.", "wieczne": "nom./acc. sg. neut.; pl.",
    "wiecznego": "gen. sg. masc./neut.", "wiecznej": "gen./dat./loc. sg. fem.",
    "wiecznemu": "dat. sg. masc./neut.", "wiecznym": "ins./loc. sg. masc./neut.; dat. pl.",
    "wieczną": "acc./ins. sg. fem.", "wiecznych": "gen./loc. pl.", "wiecznymi": "ins. pl.",
    "wieczni": "nom. pl. masc. pers.",
}


# (display, forms as tokenized without the dot, meaning) — citation abbreviations
ABBREVIATIONS = [
    ("oprac.", ["oprac"], "opracował(a) / opracowanie – edited by; compiled by"),
    ("nakł.", ["nakł"], "nakładem – published by, at the expense of"),
    ("popr.", ["popr"], "poprawione – revised (wyd. popr. – revised edition)"),
    ("uzup.", ["uzup"], "uzupełnione – supplemented, expanded"),
    ("przekł.", ["przekł"], "przekład / przełożył – translation / translated by"),
    ("zwł.", ["zwł"], "zwłaszcza – especially"),
    ("akc.", ["akc"], "akcesja – accession (number in a library or archive)"),
]


def ordinal(n):
    return f"{n}{ORD.get(n, 'th')}"


def main():
    entries = []
    for n in range(2, 22):
        r = ROMAN[n]
        if r in ("V", "X"):
            continue
        entries.append({
            "lemma": r, "pos": "numeral", "_source": "grammar",
            "senses": [{"definition_en": f"{n} (Roman numeral); w {r} wieku – in the "
                                         f"{ordinal(n)} century"
                                         + (f"; Zygmunt {r} – Sigismund {r}" if n <= 4 else "")}],
        })
        forms = []
        for end, desc in ADJ_ENDINGS.items():
            for f in (f"{r}-{end}", f"{r.lower()}{end}"):     # XVII-wieczny, xviiwieczny
                forms.append({"form": f, "tags": desc})
        entries.append({
            "lemma": f"{r}-wieczny", "pos": "adjective", "_source": "grammar",
            "senses": [{"definition_en": f"{ordinal(n)}-century (adj.)"}],
            "forms": forms,
        })
    for lemma, forms, meaning in ABBREVIATIONS:
        entries.append({"lemma": lemma, "pos": "abbreviation", "_source": "grammar",
                        "senses": [{"definition_en": meaning}],
                        "forms": [{"form": f, "tags": "abbreviation"} for f in forms]})
    OUT.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries),
                   encoding="utf-8")
    print(f"{len(entries)} entries → {OUT}")


if __name__ == "__main__":
    main()
