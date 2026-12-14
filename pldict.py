"""Shared helpers: database access, book reading, tokenizing, grammar-tag display."""
import html
import json
import re
import sqlite3
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "dictionary.db"

WORD_RE = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
POLISH_LETTERS = set("aąbcćdeęfghijklłmnńoóprsśtuwyzźżqvx")


def connect():
    if not DB_PATH.exists():
        raise SystemExit("dictionary.db not found — run: python3 build_dictionary.py")
    return sqlite3.connect(DB_PATH)


# ---------------------------------------------------------------- reading texts

INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"))  # soft hyphen, zero-width


def read_text(path):
    """Plain text from an .epub, .html or .txt file (invisible soft hyphens removed)."""
    return _read_text(path).translate(INVISIBLE)


def _read_text(path):
    path = Path(path)
    if path.suffix.lower() == ".epub":
        parts = []
        with zipfile.ZipFile(path) as z:
            for name in sorted(z.namelist()):
                if name.lower().endswith((".html", ".xhtml", ".htm")):
                    raw = z.read(name).decode("utf-8", "ignore")
                    raw = re.sub(r"<(script|style)\b.*?</\1>", " ", raw, flags=re.S | re.I)
                    parts.append(html.unescape(re.sub(r"<[^>]+>", " ", raw)))
        return "\n".join(parts)
    raw = path.read_text(encoding="utf-8", errors="ignore")
    if path.suffix.lower() in (".html", ".htm", ".xhtml"):
        raw = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return raw


def tokenize(text, known=None):
    """Words as they appear (case kept).

    Hyphenated words (when `known` is given): ebooks often keep line-break hyphens
    ("pają-kowaty", "Blavi-ken"). The parts are joined unless every part is a real word
    on its own ("biało-czerwony"), in which case the whole word and its parts are returned.
    """
    out = []
    for m in WORD_RE.finditer(text):
        w = m.group(0)
        if "-" not in w:
            out.append(w)
            continue
        joined = w.replace("-", "")
        parts = w.split("-")
        if known is not None and (joined.lower() in known
                                  or not all(p.lower() in known for p in parts)):
            out.append(joined)
        else:
            out.append(w)
            out.extend(w.split("-"))
    return out


# ---------------------------------------------------------------- lookups

def resolve(conn, form):
    """All entries a surface form leads to: [(entry_dict, how_tags_or_None, source)]."""
    lf = form.lower()
    results = []
    seen = set()
    for eid, js, src in conn.execute(
            "SELECT id, entry_json, source FROM entries WHERE lemma_lc=?", (lf,)):
        seen.add(eid)
        results.append((json.loads(js), None, src))
    for ll, pos, tags, labels in conn.execute(
            "SELECT lemma_lc, pos, tags, labels FROM inflections WHERE form=?", (lf,)):
        cands = conn.execute(
            "SELECT id, entry_json, source, pos FROM entries WHERE lemma_lc=?", (ll,)).fetchall()
        for eid, js, src, epos in pick_compatible(pos, cands, key=lambda c: c[3]):
            if eid in seen:
                continue
            seen.add(eid)
            results.append((json.loads(js), describe_tags(tags), src))
    return results


POS_GROUPS = {"proper_noun": "noun", "abbreviation": "noun", "determiner": "pronoun",
              "numeral": "numeral", "participle": "verb"}


def pos_compatible(a, b):
    return a == b or POS_GROUPS.get(a, a) == POS_GROUPS.get(b, b)


def pick_compatible(infl_pos, candidates, key):
    """Entries whose part of speech fits the inflected form; all of them if none fit."""
    fit = [c for c in candidates if pos_compatible(infl_pos, key(c))]
    return fit or candidates


def known_forms(conn):
    """Set of every lowercase form that resolves to something."""
    s = {r[0] for r in conn.execute("SELECT lemma_lc FROM entries")}
    s.update(r[0] for r in conn.execute("SELECT DISTINCT form FROM inflections"))
    return s


# ---------------------------------------------------------------- grammar tags → English

CASES = {"nom": "nom.", "gen": "gen.", "dat": "dat.", "acc": "acc.",
         "inst": "ins.", "loc": "loc.", "voc": "voc."}
NUMBERS = {"sg": "sg.", "pl": "pl."}
GENDERS = {"m1": "masc. personal", "m2": "masc. animate", "m3": "masc. inanimate",
           "f": "fem.", "n": "neut.", "n1": "neut.", "n2": "neut.", "p1": "", "p2": "", "p3": ""}
PERSONS = {"pri": "1st person", "sec": "2nd person", "ter": "3rd person"}
VERB_CLASSES = {
    "praet": "past", "cond": "conditional", "impt": "imperative", "pacta": "active participle (adverbial)", "imps": "impersonal past (-no/-to)",
    "inf": "infinitive", "pcon": "adverbial participle (-ąc)",
    "pant": "anterior adverbial participle (-wszy)", "ger": "verbal noun",
    "pact": "active participle (-ący)", "ppas": "passive participle",
    "bedzie": "future of być", "winien": "‘should’ form", "pred": "predicative",
    "aglt": "personal ending",
}
VERB_GENDERS = {"m1.m2.m3": "masc.", "m1": "masc. pers.", "f": "fem.", "n": "neut.",
                "m2.m3.f.n": "non-masc.-pers."}
DEGREES = {"com": "comparative", "sup": "superlative"}


def _describe_one(tag):
    parts = tag.split(":")
    cls = parts[0]
    if cls not in ("subst", "depr", "adj", "adja", "adjp", "adjc", "adv", "fin", "num",
                   "numcomp", "ppron12", "ppron3", "siebie", *VERB_CLASSES):
        # Wiktionary-style tag string ("genitive singular") or something unknown
        if re.fullmatch(r"[a-z0-9]+(:[a-z0-9.]+)*", tag) and ":" in tag:
            return ""          # a PoliMorf tag class we don't describe
        return tag if " " in tag else tag.replace("-", " ")
    out = []
    if cls == "fin":
        out.append("future" if "perf" in parts else "present")
    elif cls in VERB_CLASSES:
        out.append(VERB_CLASSES[cls])
    elif cls == "adja":
        out.append("adjective prefix form")
    elif cls == "adjp":
        out.append("form used after po (po polsku)")
    elif cls == "depr":
        out.append("depreciative")
    for p in parts[1:]:
        sub = p.split(".")
        if all(x in CASES for x in sub):
            out.append("/".join(CASES[x] for x in sub))
        elif p in NUMBERS:
            out.append(NUMBERS[p])
        elif p in PERSONS:
            out.append(PERSONS[p])
        elif p in DEGREES:
            out.append(DEGREES[p])
        elif p == "neg":
            out.append("negated")
        elif cls in ("praet", "cond", "winien") and p in VERB_GENDERS:
            out.append(VERB_GENDERS[p])
    return " ".join(x for x in out if x)


def describe_tags(tags):
    """'subst:sg:gen:m3|subst:sg:loc:m3' -> 'gen. sg.; loc. sg.'"""
    if not tags:
        return ""
    seen = []
    for t in tags.split("|"):
        d = _describe_one(t)
        if d and d not in seen:
            seen.append(d)
    return "; ".join(seen[:4])


GENDER_LABELS = {"m_pers": "m. pers.", "m_anim": "m. anim.", "m_inan": "m. inan.",
                 "f": "f.", "n": "n.", "pl": "pl. only"}
ASPECT_LABELS = {"imperfective": "impf.", "perfective": "pf.", "biaspectual": "impf./pf."}


def sense_text(sense):
    """(text, is_polish) for a sense: English definition, or Wikisłownik's Polish one."""
    if sense.get("definition_en"):
        return sense["definition_en"], False
    return sense.get("definition_pl", ""), True
