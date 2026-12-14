#!/usr/bin/env python3
"""Build the Polish-English dictionary database (dictionary.db) from the downloaded sources.

Usage:
    python3 build_dictionary.py            # full rebuild from data/ + generated/
    python3 build_dictionary.py --refresh  # re-import generated/ entries, inflections, examples
    python3 build_dictionary.py --stats    # show what's in the database

Sources (see PLAN.md):
    data/kaikki/kaikki-polish.jsonl.gz       English Wiktionary, Polish entries
    data/freedict/pol-eng/pol-eng.tei        FreeDict Polish-English
    data/plwiktionary/raw-wiktextract-data…  Wikisłownik (Polish Wiktionary): Polish definitions
    data/tatoeba/pol.txt                     Tatoeba sentence pairs
    data/polimorf/polimorf-*.tab.gz          PoliMorf inflection table
    generated/*.jsonl                        entries written during gap-filling (kept in git)
"""
import argparse
import gzip
import json
import re
import sqlite3
import sys
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
GENERATED = ROOT / "generated"
DB_PATH = ROOT / "dictionary.db"

SCHEMA = """
CREATE TABLE entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lemma TEXT NOT NULL,          -- display form, original capitalisation
    lemma_lc TEXT NOT NULL,       -- lowercase, used for lookups
    pos TEXT NOT NULL,
    gender TEXT,                  -- m_pers, m_anim, m_inan, f, n, pl (nouns)
    aspect TEXT,                  -- imperfective, perfective, biaspectual (verbs)
    aspect_pair TEXT,             -- aspect partner lemma (verbs)
    entry_json TEXT NOT NULL,
    source TEXT NOT NULL,         -- wiktionary, freedict, wikislownik, claude, grammar
    confidence REAL DEFAULT 1.0,
    UNIQUE(lemma, pos)
);
CREATE TABLE inflections (
    form TEXT NOT NULL,           -- lowercase surface form
    lemma_lc TEXT NOT NULL,       -- lowercase lemma (joins entries.lemma_lc)
    pos TEXT NOT NULL,
    tags TEXT,                    -- PoliMorf/Wiktionary tags, '|'-separated
    labels TEXT,                  -- usage labels from PoliMorf (daw., pot., ...)
    source TEXT NOT NULL
);
CREATE TABLE tatoeba (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pl TEXT NOT NULL,
    en TEXT NOT NULL
);
CREATE INDEX idx_entries_lemma_lc ON entries(lemma_lc);
"""

POS_MAP = {
    "noun": "noun", "verb": "verb", "adj": "adjective", "adv": "adverb",
    "pron": "pronoun", "prep": "preposition", "conj": "conjunction",
    "intj": "interjection", "num": "numeral", "particle": "particle",
    "det": "determiner", "name": "proper_noun", "phrase": "phrase",
    "prefix": "prefix", "suffix": "suffix", "proverb": "proverb",
    "prep_phrase": "prepositional_phrase", "contraction": "contraction",
    "abbrev": "abbreviation", "symbol": "symbol", "character": "character",
    "combining_form": "combining_form", "interfix": "interfix",
}

# Sense tags worth showing to a learner
REGISTER_TAGS = {
    "archaic", "obsolete", "dated", "rare", "colloquial", "informal", "vulgar",
    "slang", "derogatory", "offensive", "humorous", "literary", "poetic", "formal",
    "dialectal", "regional", "figuratively", "ironic", "childish", "euphemistic",
    "Middle-Polish", "Old-Polish",
}

# PoliMorf tag class -> our POS
POLIMORF_POS = {
    "subst": "noun", "depr": "noun",
    "adj": "adjective", "adja": "adjective", "adjp": "adjective", "adjc": "adjective",
    "adv": "adverb",
    "fin": "verb", "bedzie": "verb", "praet": "verb", "impt": "verb", "imps": "verb",
    "inf": "verb", "pcon": "verb", "pant": "verb", "ger": "verb", "pact": "verb",
    "ppas": "verb", "winien": "verb", "pred": "verb", "aglt": "verb",
    "num": "numeral", "numcol": "numeral",
    "ppron12": "pronoun", "ppron3": "pronoun", "siebie": "pronoun",
    "prep": "preposition", "conj": "conjunction", "comp": "conjunction",
    "qub": "particle", "part": "particle", "interj": "interjection",
    "brev": "abbreviation", "burk": "other",
}
PROPER_CATEGORIES = ("nazwa_geograficzna", "imię", "nazwisko", "nazwa_organizacji",
                     "nazwa_firmy", "nazwa_własna", "nazwa_obiektu", "nazwa_wydarzenia")

FREEDICT_POS = {
    "n": "noun", "v": "verb", "adj": "adjective", "adv": "adverb", "pn": "proper_noun",
    "pron": "pronoun", "prep": "preposition", "conj": "conjunction", "int": "interjection",
    "num": "numeral", "part": "particle", "abbr": "abbreviation", "phr": "phrase",
    "acronym": "abbreviation", "abbreviation": "abbreviation", "interjection": "interjection",
    "idiom": "phrase", "proverb": "proverb", "cardinalNumeral": "numeral",
    "particle": "particle", "pronoun": "pronoun", "prefix": "prefix", "conjunction": "conjunction",
    "preposition": "preposition",
}


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def clean_lemma_ref(s):
    """'zrobić<l:dialectal>' / 'a,b' -> 'zrobić'"""
    return re.sub(r"<[^>]*>", "", s.split(",")[0]).strip() or None


# ---------------------------------------------------------------- Wiktionary

def parse_gender(entry):
    code = None
    for ht in entry.get("head_templates", []):
        args = ht.get("args", {})
        if ht.get("name") == "pl-noun":
            code = args.get("1")
        elif ht.get("name") == "head":
            code = args.get("g")
        if code:
            break
    if code:
        c = code.lower()
        if c.startswith("m-p"):
            return "m_pers"
        if c.startswith("m-an"):
            return "m_anim"
        if c.startswith("m-in"):
            return "m_inan"
        if c.startswith("f"):
            return "f"
        if c.startswith("n") and not c.startswith("nv"):
            return "n"
        if "pl" in c:
            return "pl"
    tags = {t for s in entry.get("senses", []) for t in s.get("tags", [])}
    if "masculine" in tags:
        if "person" in tags or "virile" in tags:
            return "m_pers"
        if "animal-not-person" in tags or "animate" in tags:
            return "m_anim"
        return "m_inan"
    if "feminine" in tags:
        return "f"
    if "neuter" in tags:
        return "n"
    return None


def parse_aspect(entry):
    aspect = pair = None
    for ht in entry.get("head_templates", []):
        if ht.get("name") != "pl-verb":
            continue
        args = ht.get("args", {})
        a = args.get("1", "")
        if a == "impf":
            aspect, pair = "imperfective", args.get("pf")
        elif a == "pf":
            aspect, pair = "perfective", args.get("impf")
        elif a in ("both", "impf-pf", "pf-impf", "biasp"):
            aspect = "biaspectual"
        break
    if not aspect:
        tags = {t for s in entry.get("senses", []) for t in s.get("tags", [])}
        if "imperfective" in tags and "perfective" in tags:
            aspect = "biaspectual"
        elif "imperfective" in tags:
            aspect = "imperfective"
        elif "perfective" in tags:
            aspect = "perfective"
    return aspect, clean_lemma_ref(pair) if pair else None


def clean_etymology(text):
    """Drop the 'Etymology tree' word-list block kaikki puts in front of the prose."""
    if not text:
        return None
    lines = [l for l in text.split("\n") if l.strip()]
    if lines and lines[0].strip() == "Etymology tree":
        lines = [l for l in lines[1:] if l.rstrip().endswith((".", ")", ";")) or len(l) > 60]
    return " ".join(lines).strip() or None


def parse_sense(s):
    glosses = s.get("glosses") or []
    if not glosses:
        return None
    sense = {"definition_en": glosses[-1]}
    reg = sorted(t.replace("-", " ") for t in s.get("tags", []) if t in REGISTER_TAGS)
    if reg:
        sense["labels"] = reg
    exs = []
    for ex in s.get("examples") or []:
        en = ex.get("english") or ex.get("translation")
        if ex.get("text") and en and len(ex["text"]) < 200:
            exs.append({"pl": ex["text"], "en": en})
        if len(exs) >= 2:
            break
    if exs:
        sense["examples"] = exs
    return sense


DERIVATION_TAGS = {"diminutive", "augmentative", "endearing", "pejorative", "derogatory",
                   "abbreviation", "acronym", "initialism", "clipping", "misspelling",
                   "nonstandard", "female", "male"}
GRAMMAR_TAGS = {"nominative", "genitive", "dative", "accusative", "instrumental", "locative",
                "vocative", "singular", "plural", "first-person", "second-person",
                "third-person", "present", "past", "future", "conditional", "imperative",
                "participle", "noun-from-verb", "comparative", "superlative", "impersonal",
                "adverbial", "infinitive", "virile", "nonvirile"}


def is_inflection_link(tags):
    """'genitive singular of X' yes; 'diminutive of X' / 'female equivalent of X' no:
    those are separate words with their own entries, not forms of X."""
    t = set(tags)
    if t & DERIVATION_TAGS:
        return False
    return bool(t & GRAMMAR_TAGS)


def import_wiktionary(conn):
    path = DATA / "kaikki/kaikki-polish.jsonl.gz"
    log(f"Wiktionary: reading {path.name}")
    merged = {}            # (word, pos) -> entry dict
    wikt_forms = []        # (form, lemma, pos, tags)
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            word = e.get("word", "").strip()
            pos = POS_MAP.get(e.get("pos"))
            if not word or not pos:
                continue
            real = []
            for s in e.get("senses", []):
                if s.get("form_of") or "form-of" in s.get("tags", []):
                    tags = [t for t in s.get("tags", [])
                            if t not in ("form-of", "error-unrecognized-form")]
                    if is_inflection_link(tags):
                        for fo in s.get("form_of") or []:
                            if fo.get("word"):
                                wikt_forms.append((word, fo["word"], pos, " ".join(tags)))
                    continue
                if "no-gloss" in s.get("tags", []):
                    continue
                ps = parse_sense(s)
                if ps:
                    real.append(ps)
            # inflection tables
            for fm in e.get("forms", []):
                if fm.get("source") in ("declension", "conjugation", "inflection"):
                    ft = fm.get("form", "")
                    tags = fm.get("tags", [])
                    if ft and " " not in ft and "table-tags" not in tags \
                            and "inflection-template" not in tags:
                        wikt_forms.append((ft, word, pos, " ".join(tags)))
            if not real:
                continue
            key = (word, pos)
            if key not in merged:
                ipa = next((x["ipa"] for x in e.get("sounds", [])
                            if x.get("ipa") and not x.get("tags")), None)
                merged[key] = {"lemma": word, "pos": pos, "senses": [],
                               "gender": parse_gender(e) if pos in ("noun", "proper_noun") else None,
                               "aspect": None, "aspect_pair": None,
                               "pronunciation": ipa}
                if pos == "verb":
                    merged[key]["aspect"], merged[key]["aspect_pair"] = parse_aspect(e)
                ety = clean_etymology(e.get("etymology_text"))
                if ety:
                    merged[key]["etymology"] = ety if len(ety) <= 300 else ety[:297] + "…"
            merged[key]["senses"].extend(real)

    rows = []
    for (word, pos), ent in merged.items():
        ent = {k: v for k, v in ent.items() if v}
        rows.append((word, word.lower(), pos, ent.get("gender"), ent.get("aspect"),
                     ent.get("aspect_pair"), json.dumps(ent, ensure_ascii=False),
                     "wiktionary", 1.0))
    conn.executemany("""INSERT OR IGNORE INTO entries
        (lemma, lemma_lc, pos, gender, aspect, aspect_pair, entry_json, source, confidence)
        VALUES (?,?,?,?,?,?,?,?,?)""", rows)
    conn.commit()
    log(f"Wiktionary: {len(rows):,} entries, {len(wikt_forms):,} form links")
    return wikt_forms


# ---------------------------------------------------------------- FreeDict

def import_freedict(conn):
    path = DATA / "freedict/pol-eng/pol-eng.tei"
    log(f"FreeDict: reading {path.name}")
    ns = {"t": "http://www.tei-c.org/ns/1.0"}
    existing = {r[0] for r in conn.execute("SELECT lemma_lc FROM entries")}
    tree = ET.parse(path)
    rows = []
    for entry in tree.getroot().iter("{http://www.tei-c.org/ns/1.0}entry"):
        orth = entry.find(".//t:orth", ns)
        if orth is None or not (orth.text or "").strip():
            continue
        word = orth.text.strip()
        if word.lower() in existing:
            continue
        pos_el = entry.find(".//t:pos", ns)
        pos = FREEDICT_POS.get((pos_el.text or "").strip() if pos_el is not None else "", "other")
        quotes = []
        for q in entry.iterfind(".//t:cit[@type='trans']/t:quote", ns):
            if q.text and q.text.strip() not in quotes:
                quotes.append(q.text.strip())
        if not quotes:
            continue
        ent = {"lemma": word, "pos": pos, "senses": [{"definition_en": "; ".join(quotes[:8])}]}
        rows.append((word, word.lower(), pos, None, None, None,
                     json.dumps(ent, ensure_ascii=False), "freedict", 0.9))
        existing.add(word.lower())
    conn.executemany("""INSERT OR IGNORE INTO entries
        (lemma, lemma_lc, pos, gender, aspect, aspect_pair, entry_json, source, confidence)
        VALUES (?,?,?,?,?,?,?,?,?)""", rows)
    conn.commit()
    log(f"FreeDict: {len(rows):,} new entries (words Wiktionary lacks)")


# ---------------------------------------------------------------- Wikisłownik (Polish Wiktionary)

PL_RAW_LABELS = {"stpol.": "Old Polish", "przest.": "obsolete", "daw.": "archaic",
                 "gw.": "dialectal", "pot.": "colloquial", "książk.": "literary",
                 "rzad.": "rare", "wulg.": "vulgar", "żart.": "humorous", "poet.": "poetic"}
PL_TAGS = REGISTER_TAGS | {"diminutive", "augmentative", "pejorative", "endearing"}


def import_wikislownik(conn):
    """Polish-language definitions for words no other source has (shown marked 'PL')."""
    path = DATA / "plwiktionary/raw-wiktextract-data.jsonl.gz"
    if not path.exists():
        log("Wikisłownik: not downloaded, skipped")
        return []
    existing = {r[0] for r in conn.execute("SELECT lemma_lc FROM entries")}
    merged, forms, n_en = {}, [], 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            if e.get("lang_code") != "pl":
                continue
            word = e.get("word", "").strip()
            pos = POS_MAP.get(e.get("pos")) or {"adv_phrase": "phrase", "adj_phrase": "phrase"}.get(e.get("pos"))
            if not word or not pos or word.lower() in existing:
                continue
            if "form-of" in (e.get("tags") or []):
                continue
            senses = []
            for s in e.get("senses", []):
                if s.get("form_of") or "form-of" in (s.get("tags") or []) or not s.get("glosses"):
                    continue
                gl = s["glosses"][-1].strip()
                if not gl:
                    continue
                sense = {"definition_pl": gl}
                labels = sorted({t.replace("-", " ") for t in (s.get("tags") or []) if t in PL_TAGS}
                                | {PL_RAW_LABELS[r] for r in (s.get("raw_tags") or []) if r in PL_RAW_LABELS})
                if labels:
                    sense["labels"] = labels
                ex = [x["text"] for x in (s.get("examples") or []) if x.get("text") and len(x["text"]) < 160]
                if ex:
                    sense["examples"] = [{"pl": ex[0]}]
                senses.append(sense)
            if not senses:
                continue
            key = (word, pos)
            ent = merged.setdefault(key, {"lemma": word, "pos": pos, "senses": [], "pl_only": True})
            ent["senses"].extend(senses)
            en = list(dict.fromkeys(t["word"] for t in (e.get("translations") or [])
                                    if t.get("lang_code") == "en" and t.get("word")))
            if en and "translations_en" not in ent:
                ent["translations_en"] = en[:6]
                n_en += 1
            tags = set(e.get("tags") or [])
            if pos in ("noun", "proper_noun") and "gender" not in ent:
                g = ("m_pers" if {"masculine", "person"} <= tags or "virile" in tags else
                     "m_anim" if {"masculine", "animate"} <= tags else
                     "m_inan" if "masculine" in tags else
                     "f" if "feminine" in tags else "n" if "neuter" in tags else None)
                if g:
                    ent["gender"] = g
            for fm in e.get("forms") or []:
                ft = fm.get("form", "")
                if ft and " " not in ft and ft.lower() != word.lower():
                    forms.append((ft, word, pos, " ".join(fm.get("tags") or [])))
    rows = [(w, w.lower(), p, ent.get("gender"), None, None,
             json.dumps(ent, ensure_ascii=False), "wikislownik", 0.95)
            for (w, p), ent in merged.items()]
    conn.executemany("""INSERT OR IGNORE INTO entries
        (lemma, lemma_lc, pos, gender, aspect, aspect_pair, entry_json, source, confidence)
        VALUES (?,?,?,?,?,?,?,?,?)""", rows)
    conn.commit()
    log(f"Wikisłownik: {len(rows):,} new entries (Polish definitions; {n_en} with English translations)")
    return forms


# ---------------------------------------------------------------- generated entries

def import_generated(conn):
    """Entries written during gap-filling live in generated/*.jsonl so rebuilds keep them."""
    conn.execute("DELETE FROM entries WHERE source IN ('claude', 'grammar')")
    n = 0
    for path in sorted(GENERATED.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ent = json.loads(line)
            source = ent.pop("_source", "claude")
            # same name/word gap-filled from several books: keep every form seen
            prev = conn.execute("SELECT entry_json FROM entries WHERE lemma=? AND pos=? "
                                "AND source IN ('claude','grammar')",
                                (ent["lemma"], ent["pos"])).fetchone()
            if prev:
                old_forms = json.loads(prev[0]).get("forms", [])
                have = {f["form"] for f in ent.get("forms", [])}
                ent["forms"] = ent.get("forms", []) + [f for f in old_forms if f["form"] not in have]
            conn.execute("""INSERT OR REPLACE INTO entries
                (lemma, lemma_lc, pos, gender, aspect, aspect_pair, entry_json, source, confidence)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (ent["lemma"], ent["lemma"].lower(), ent["pos"], ent.get("gender"),
                 ent.get("aspect"), ent.get("aspect_pair"),
                 json.dumps(ent, ensure_ascii=False), source,
                 0.8 if source == "claude" else 1.0))
            n += 1
    # a word written by hand replaces a Polish-only Wikisłownik entry for it
    conn.execute("""DELETE FROM entries WHERE source='wikislownik' AND lemma_lc IN
                    (SELECT lemma_lc FROM entries WHERE source IN ('claude','grammar'))""")
    conn.commit()
    log(f"Generated: {n:,} entries from generated/")


# ---------------------------------------------------------------- inflections

def polimorf_path():
    paths = sorted((DATA / "polimorf").glob("polimorf-*.tab.gz"))
    if not paths:
        sys.exit("PoliMorf file missing in data/polimorf/")
    return paths[-1]


def iter_polimorf():
    """Yield (form, lemma, pos, tag, labels) for every PoliMorf row."""
    with gzip.open(polimorf_path(), "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or "\t" not in line:
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) < 3:
                continue
            form, lemma, tag = p[0], p[1].split(":")[0], p[2]
            cat = p[3] if len(p) > 3 else ""
            labels = p[4] if len(p) > 4 else ""
            pos = POLIMORF_POS.get(tag.split(":")[0], "other")
            if pos == "noun" and cat.startswith(PROPER_CATEGORIES):
                pos = "proper_noun"
            yield form, lemma, pos, tag, labels


def import_inflections(conn, wikt_forms=None):
    conn.execute("DELETE FROM inflections")
    known = {r[0] for r in conn.execute("SELECT DISTINCT lemma_lc FROM entries")}
    log(f"Inflections: linking forms for {len(known):,} known lemmas")
    groups = defaultdict(lambda: [set(), set()])   # (form, lemma_lc, pos) -> [tags, labels]
    n_rows = 0
    for form, lemma, pos, tag, labels in iter_polimorf():
        lf, ll = form.lower(), lemma.lower()
        if ll not in known or lf == ll:
            continue
        g = groups[(lf, ll, pos)]
        g[0].add(tag)
        if labels:
            g[1].add(labels)
        n_rows += 1
    log(f"Inflections: {n_rows:,} PoliMorf rows matched")
    wikt_only = set()
    for form, lemma, pos, tags in wikt_forms or []:
        lf, ll = form.lower(), lemma.lower()
        if ll not in known or lf == ll:
            continue
        key = (lf, ll, pos)
        if key not in groups:
            wikt_only.add(key)
        if key in wikt_only:          # PoliMorf tags are cleaner; use Wiktionary's only as fallback
            groups[key][0].add(tags)
    # extra form → lemma links written by hand: generated/*.forms.tsv
    #   form <TAB> lemma <TAB> pos <TAB> description (e.g. "dialectal 1st person pl.")
    for path in sorted(GENERATED.glob("*.forms.tsv")):
        for line in path.read_text(encoding="utf-8").splitlines():
            p = [c.strip() for c in line.split("\t")]
            if len(p) < 3 or line.startswith("#"):
                continue
            key = (p[0].lower(), p[1].lower(), p[2])
            if key[1] not in known:
                log(f"  warning: {path.name}: lemma '{p[1]}' has no entry (form '{p[0]}')")
                continue
            if key not in groups:
                wikt_only.add(key)
                groups[key][0].add(p[3] if len(p) > 3 else "")
    # forms listed on generated entries (names PoliMorf doesn't know)
    for js, in conn.execute("SELECT entry_json FROM entries WHERE source IN ('claude','grammar')"):
        ent = json.loads(js)
        for fm in ent.get("forms", []):
            key = (fm["form"].lower(), ent["lemma"].lower(), ent["pos"])
            if key[0] != key[1] and key not in groups:
                wikt_only.add(key)
                groups[key][0].add(fm.get("tags", ""))
    batch = []
    for (lf, ll, pos), (tags, labels) in groups.items():
        src = "wiktionary" if (lf, ll, pos) in wikt_only else "polimorf"
        batch.append((lf, ll, pos, "|".join(sorted(t for t in tags if t)),
                      "|".join(sorted(labels)), src))
        if len(batch) >= 200_000:
            conn.executemany("INSERT INTO inflections VALUES (?,?,?,?,?,?)", batch)
            batch.clear()
    conn.executemany("INSERT INTO inflections VALUES (?,?,?,?,?,?)", batch)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_infl_form ON inflections(form)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_infl_lemma ON inflections(lemma_lc)")
    conn.commit()
    log(f"Inflections: {len(groups):,} form→lemma links stored")


def save_wikt_forms(conn, wikt_forms):
    """Keep Wiktionary form links so --refresh doesn't need to re-read the 90 MB dump."""
    conn.execute("DROP TABLE IF EXISTS wikt_forms")
    conn.execute("CREATE TABLE wikt_forms (form TEXT, lemma TEXT, pos TEXT, tags TEXT)")
    conn.executemany("INSERT INTO wikt_forms VALUES (?,?,?,?)", wikt_forms)
    conn.commit()


# ---------------------------------------------------------------- Tatoeba

WORD_RE = re.compile(r"[^\W\d_]+")


def import_tatoeba(conn):
    path = DATA / "tatoeba/pol.txt"
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        p = line.split("\t")
        if len(p) >= 2:
            rows.append((p[1], p[0]))
    conn.execute("DELETE FROM tatoeba")
    conn.executemany("INSERT INTO tatoeba (pl, en) VALUES (?,?)", rows)
    conn.commit()
    log(f"Tatoeba: {len(rows):,} sentence pairs")


def attach_tatoeba_examples(conn, per_entry=2):
    """Give entries without examples up to two short Tatoeba sentences using that word."""
    form_to_lemmas = defaultdict(set)
    for form, ll in conn.execute("SELECT form, lemma_lc FROM inflections"):
        form_to_lemmas[form].add(ll)
    lemmas = {r[0] for r in conn.execute("SELECT DISTINCT lemma_lc FROM entries")}
    candidates = defaultdict(list)
    seen_pl = set()
    for pl, en in conn.execute("SELECT pl, en FROM tatoeba ORDER BY length(pl)"):
        if pl in seen_pl or len(pl) > 90:
            continue
        seen_pl.add(pl)
        hit = set()
        for tok in WORD_RE.findall(pl.lower()):
            if tok in lemmas:
                hit.add(tok)
            hit |= form_to_lemmas.get(tok, set())
        for ll in hit:
            if len(candidates[ll]) < per_entry:
                candidates[ll].append({"pl": pl, "en": en})
    n = 0
    updates = []
    for eid, ll, js in conn.execute("SELECT id, lemma_lc, entry_json FROM entries"):
        if ll not in candidates:
            continue
        ent = json.loads(js)
        ent.pop("tatoeba", None)
        if any(s.get("examples") for s in ent.get("senses", [])):
            continue
        ent["tatoeba"] = candidates[ll]
        updates.append((json.dumps(ent, ensure_ascii=False), eid))
        n += 1
    conn.executemany("UPDATE entries SET entry_json=? WHERE id=?", updates)
    conn.commit()
    log(f"Tatoeba: attached example sentences to {n:,} entries")


# ---------------------------------------------------------------- stats

def stats(conn):
    print("\nEntries by source:")
    for src, n in conn.execute("SELECT source, COUNT(*) FROM entries GROUP BY source ORDER BY 2 DESC"):
        print(f"  {src:12} {n:>9,}")
    print("\nEntries by part of speech (top 12):")
    for pos, n in conn.execute("SELECT pos, COUNT(*) FROM entries GROUP BY pos ORDER BY 2 DESC LIMIT 12"):
        print(f"  {pos:16} {n:>9,}")
    n_inf = conn.execute("SELECT COUNT(*) FROM inflections").fetchone()[0]
    n_forms = conn.execute("SELECT COUNT(DISTINCT form) FROM inflections").fetchone()[0]
    print(f"\nInflection links: {n_inf:,}  ({n_forms:,} distinct lookupable forms)")
    n_g = conn.execute("SELECT COUNT(*) FROM entries WHERE gender IS NOT NULL").fetchone()[0]
    n_a = conn.execute("SELECT COUNT(*) FROM entries WHERE aspect IS NOT NULL").fetchone()[0]
    n_p = conn.execute("SELECT COUNT(*) FROM entries WHERE aspect_pair IS NOT NULL").fetchone()[0]
    print(f"Nouns with gender: {n_g:,}   verbs with aspect: {n_a:,} (with partner: {n_p:,})")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true",
                    help="re-import generated/ entries, then relink inflections and examples")
    ap.add_argument("--stats", action="store_true", help="show database statistics")
    args = ap.parse_args()

    if args.stats:
        stats(sqlite3.connect(DB_PATH))
        return

    if args.refresh:
        conn = sqlite3.connect(DB_PATH)
        import_generated(conn)
        wikt_forms = conn.execute("SELECT form, lemma, pos, tags FROM wikt_forms").fetchall()
        import_inflections(conn, wikt_forms)
        attach_tatoeba_examples(conn)
        stats(conn)
        return

    tmp = DB_PATH.with_suffix(".building.db")
    tmp.unlink(missing_ok=True)
    conn = sqlite3.connect(tmp)
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.executescript(SCHEMA)
    wikt_forms = import_wiktionary(conn)
    import_freedict(conn)
    import_generated(conn)
    wikt_forms += import_wikislownik(conn)    # only words no source above has
    save_wikt_forms(conn, wikt_forms)
    import_inflections(conn, wikt_forms)
    import_tatoeba(conn)
    attach_tatoeba_examples(conn)
    conn.execute("VACUUM")
    conn.close()
    tmp.replace(DB_PATH)
    log(f"Done: {DB_PATH}")
    stats(sqlite3.connect(DB_PATH))


if __name__ == "__main__":
    main()
