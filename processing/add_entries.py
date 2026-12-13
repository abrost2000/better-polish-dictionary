#!/usr/bin/env python3
"""Turn hand-written gap-fill lists into generated/*.jsonl entries.

Words file (TSV, one entry per line; '#' lines ignored):
    lemma <TAB> pos <TAB> sense 1 | sense 2 ... [<TAB> labels, comma-separated]
    zasyczeć	verb	to hiss (once, suddenly)
    waszmość	noun	your honour (polite address among the nobility)	archaic

Names file (TSV): grammar-only entries, no descriptions (avoids spoilers):
    lemma <TAB> gender (m_pers, m_anim, m_inan, f, n, pl) <TAB> forms seen, comma-separated
    Geralt	m_pers	Geralta,Geraltowi,Geraltem

Gender and aspect are filled in from PoliMorf where it knows the word.

    python3 processing/add_entries.py words  list.tsv generated/witcher-1.jsonl
    python3 processing/add_entries.py names  names.tsv generated/witcher-1-names.jsonl
Then: python3 build_dictionary.py --refresh
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build_dictionary import iter_polimorf  # noqa: E402

PM_GENDER = {"m1": "m_pers", "m2": "m_anim", "m3": "m_inan", "f": "f", "n": "n"}


def polimorf_info(lemmas):
    """lemma -> {'gender': ..., 'aspect': ...} from PoliMorf tags."""
    want = {l.lower() for l in lemmas}
    info = defaultdict(lambda: {"genders": set(), "aspects": set(), "pt": False})
    for form, lemma, pos, tag, labels in iter_polimorf():
        if lemma.lower() not in want:
            continue
        parts = tag.split(":")
        d = info[(lemma.lower(), pos)]
        if parts[0] in ("subst", "depr"):
            for g in parts[3].split(".") if len(parts) > 3 else []:
                if g in PM_GENDER:
                    d["genders"].add(PM_GENDER[g])
            if "pt" in parts:
                d["pt"] = True
        for p in parts:
            if p in ("perf", "imperf", "imperf.perf"):
                d["aspects"].add(p)
    return info


def load(path):
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            rows.append([c.strip() for c in line.split("\t")])
    return rows


def write(entries, out):
    """Merge into out (same lemma+pos replaced)."""
    out = Path(out)
    existing = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                existing[(e["lemma"], e["pos"])] = e
    for e in entries:
        existing[(e["lemma"], e["pos"])] = e
    out.parent.mkdir(exist_ok=True)
    out.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n"
                           for e in sorted(existing.values(), key=lambda e: e["lemma"].lower())),
                   encoding="utf-8")
    print(f"{len(entries)} entries written, {len(existing)} total in {out}")


def cmd_words(src, out):
    rows = load(src)
    info = polimorf_info([r[0] for r in rows])
    entries, unknown = [], []
    for r in rows:
        if len(r) < 3:
            sys.exit(f"bad line (need lemma, pos, definition): {r}")
        lemma, pos, defs = r[0], r[1], r[2]
        labels = [l.strip() for l in r[3].split(",")] if len(r) > 3 and r[3] else []
        e = {"lemma": lemma, "pos": pos, "_source": "claude",
             "senses": [{"definition_en": d.strip()} for d in defs.split("|") if d.strip()]}
        if labels:
            for s in e["senses"]:
                s["labels"] = labels
        pm_pos = "proper_noun" if pos == "proper_noun" else pos
        d = info.get((lemma.lower(), pm_pos)) or info.get((lemma.lower(), "noun"))
        if d is None and pos not in ("interjection", "particle", "phrase"):
            unknown.append(lemma)
        if d and pos in ("noun", "proper_noun"):
            if d["pt"]:
                e["gender"] = "pl"
            elif len(d["genders"]) >= 1:
                g = d["genders"]
                e["gender"] = "m_pers" if "m_pers" in g else sorted(g)[0]
        if d and pos == "verb":
            a = d["aspects"]
            e["aspect"] = ("biaspectual" if "imperf.perf" in a or a >= {"perf", "imperf"}
                           else "perfective" if "perf" in a else "imperfective" if a else None)
            if not e["aspect"]:
                del e["aspect"]
        entries.append(e)
    if unknown:
        print(f"note: not in PoliMorf (no inflections will be linked): {', '.join(unknown)}")
    write(entries, out)


# Endings → description, for names PoliMorf doesn't know (best effort).
NAME_ENDINGS = {
    "m": [("owi", "subst:sg:dat:m1"), ("em", "subst:sg:inst:m1"), ("ie", "subst:sg:loc.voc:m1"),
          ("u", "subst:sg:loc.voc:m1"), ("a", "subst:sg:gen.acc:m1"), ("owie", "subst:pl:nom:m1"),
          ("ów", "subst:pl:gen.acc:m1")],
    "f": [("ę", "subst:sg:acc:f"), ("ą", "subst:sg:inst:f"), ("o", "subst:sg:voc:f"),
          ("y", "subst:sg:gen:f"), ("i", "subst:sg:gen.dat.loc:f"), ("ie", "subst:sg:dat.loc:f")],
    "n": [("a", "subst:sg:gen:n"), ("u", "subst:sg:dat.loc:n"), ("em", "subst:sg:inst:n")],
}


def guess_tag(lemma, form, gender):
    key = "m" if gender.startswith("m") else gender if gender in ("f", "n") else "m"
    stem = lemma[:-1] if key == "f" and lemma.endswith("a") else lemma
    rest = form[len(stem):] if form.lower().startswith(stem.lower()) else None
    for ending, tag in NAME_ENDINGS[key]:
        if rest is not None and rest.lower() == ending:
            return tag.replace("m1", {"m_anim": "m2", "m_inan": "m3"}.get(gender, "m1"))
    return "subst"


def cmd_names(src, out):
    entries = []
    for r in load(src):
        lemma, gender = r[0], r[1]
        forms = [f.strip() for f in r[2].split(",")] if len(r) > 2 and r[2] else []
        e = {"lemma": lemma, "pos": "proper_noun", "_source": "grammar",
             "senses": [{"definition_en": "(name)"}]}
        if gender and gender != "-":
            e["gender"] = gender
        e["forms"] = [{"form": f, "tags": guess_tag(lemma, f, gender or "m_pers")}
                      for f in forms if f.lower() != lemma.lower()]
        entries.append(e)
    write(entries, out)


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("words", "names"):
        sys.exit(__doc__)
    (cmd_words if sys.argv[1] == "words" else cmd_names)(sys.argv[2], sys.argv[3])
