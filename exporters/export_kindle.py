#!/usr/bin/env python3
"""Export dictionary.db to a Kindle dictionary (build/kindle/Polish-English.mobi).

Every entry lists its inflected forms as <idx:iform>, so tapping *psa* on the Kindle opens
*pies*. Writes XHTML + OPF to build/kindle/ and compiles them with kindlegen, which ships
inside Amazon's Kindle Previewer (brew install --cask kindle-previewer).

    python3 exporters/export_kindle.py            # export + compile
    python3 exporters/export_kindle.py --no-compile
"""
import argparse
import glob
import html
import json
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pldict  # noqa: E402

OUT_DIR = pldict.ROOT / "build" / "kindle"
DICT_NAME = "Polish-English"
ENTRIES_PER_FILE = 10_000
MAX_SENSES = 8

POS_ABBR = {"noun": "n.", "proper_noun": "name", "verb": "v.", "adjective": "adj.",
            "adverb": "adv.", "pronoun": "pron.", "preposition": "prep.",
            "conjunction": "conj.", "interjection": "interj.", "numeral": "num.",
            "particle": "part.", "abbreviation": "abbr.", "phrase": "phr."}


def esc(s):
    return html.escape(s, quote=True)


def find_kindlegen():
    found = shutil.which("kindlegen")
    if found:
        return found
    # extracted without installing (see README): data/kindle-previewer/expanded/...
    local = str(pldict.ROOT / "data/kindle-previewer/expanded/**/kindlegen")
    for pattern in (local, "/Applications/Kindle Previewer*.app/Contents/lib/fc/bin/kindlegen",
                    "/Applications/Kindle Previewer*.app/Contents/**/kindlegen"):
        hits = glob.glob(pattern, recursive=True)
        if hits:
            return hits[0]
    return None


def entry_html(ent, source):
    """Compact definition: grammar line, numbered senses, a couple of examples."""
    gram = [POS_ABBR.get(ent["pos"], ent["pos"])]
    if ent.get("gender"):
        gram.append(pldict.GENDER_LABELS[ent["gender"]])
    if ent.get("aspect"):
        a = pldict.ASPECT_LABELS[ent["aspect"]]
        if ent.get("aspect_pair"):
            a += f" (↔ {ent['aspect_pair']})"
        gram.append(a)
    if source == "claude":
        gram.append("[AI]")
    elif source == "wikislownik":
        gram.append("[PL]")
    parts = [f"<i>{esc(' · '.join(gram))}</i>"]
    if ent.get("translations_en"):
        parts.append(f"<b>EN:</b> {esc(', '.join(ent['translations_en']))}")
    senses = ent.get("senses", [])[:MAX_SENSES]
    for i, s in enumerate(senses, 1):
        lab = f"<i>({esc(', '.join(s['labels']))})</i> " if s.get("labels") else ""
        num = f"<b>{i}.</b> " if len(senses) > 1 else ""
        text, is_pl = pldict.sense_text(s)
        line = f"{num}{'<b>PL</b> ' if is_pl else ''}{lab}{esc(text)}"
        ex = (s.get("examples") or [])[:1]
        if ex:
            line += f" <i>{esc(ex[0]['pl'])}</i>" + (f" – {esc(ex[0]['en'])}" if ex[0].get("en") else "")
        parts.append(line)
    for ex in ent.get("tatoeba", [])[:1]:
        parts.append(f"<i>{esc(ex['pl'])}</i> – {esc(ex['en'])}")
    return "<br/>".join(parts)


def write_xhtml(path, chunk):
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                '<html xmlns:math="http://exslt.org/math" xmlns:svg="http://www.w3.org/2000/svg" '
                'xmlns:tl="https://kindlegen.s3.amazonaws.com/AmazonKindlePublishingGuidelines.pdf" '
                'xmlns:saxon="http://saxon.sf.net/" xmlns:xs="http://www.w3.org/2001/XMLSchema" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
                'xmlns:cx="https://kindlegen.s3.amazonaws.com/AmazonKindlePublishingGuidelines.pdf" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:mbp="https://kindlegen.s3.amazonaws.com/AmazonKindlePublishingGuidelines.pdf" '
                'xmlns:mmc="https://kindlegen.s3.amazonaws.com/AmazonKindlePublishingGuidelines.pdf" '
                'xmlns:idx="https://kindlegen.s3.amazonaws.com/AmazonKindlePublishingGuidelines.pdf">\n'
                '<head><meta http-equiv="Content-Type" content="text/html; charset=utf-8"/></head>\n'
                '<body><mbp:frameset>\n')
        for lemma, body, forms in chunk:
            f.write(f'<idx:entry name="default" scriptable="yes" spell="yes">'
                    f'<idx:orth value="{esc(lemma)}"><b>{esc(lemma)}</b>')
            if forms:
                f.write("<idx:infl>")
                f.write("".join(f'<idx:iform value="{esc(x)}" exact="yes"/>' for x in forms))
                f.write("</idx:infl>")
            f.write(f"</idx:orth><br/>{body}</idx:entry><hr/>\n")
        f.write("</mbp:frameset></body></html>\n")


def write_opf(files, n_entries, n_forms):
    items = "\n".join(f'    <item id="c{i}" href="{fn}" media-type="application/xhtml+xml"/>'
                      for i, fn in enumerate(files))
    spine = "\n".join(f'    <itemref idref="c{i}"/>' for i in range(len(files)))
    (OUT_DIR / "cover.html").write_text(
        f'<?xml version="1.0" encoding="utf-8"?><html><head><meta http-equiv="Content-Type" '
        f'content="text/html; charset=utf-8"/></head><body><h1>{DICT_NAME}</h1>'
        f"<p>{n_entries:,} entries, {n_forms:,} inflected forms.</p>"
        "<p>Sources: English Wiktionary and Wikisłownik via kaikki.org (CC BY-SA), PoliMorf/SGJP (BSD), "
        "FreeDict pol-eng, Tatoeba (CC BY). Entries marked [AI] were written during "
        "gap-filling; [PL] entries have only a Polish definition (from Wikisłownik).</p></body></html>", encoding="utf-8")
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package unique-identifier="uid" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <metadata>
    <dc-metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
      <dc:Identifier id="uid">polish-english-dict</dc:Identifier>
      <dc:Title>{DICT_NAME}</dc:Title>
      <dc:Language>pl</dc:Language>
      <dc:Creator>better-polish-dictionary</dc:Creator>
      <dc:Date>{time.strftime('%Y-%m-%d')}</dc:Date>
    </dc-metadata>
    <x-metadata>
      <DictionaryInLanguage>pl</DictionaryInLanguage>
      <DictionaryOutLanguage>en</DictionaryOutLanguage>
      <DefaultLookupIndex>default</DefaultLookupIndex>
    </x-metadata>
  </metadata>
  <manifest>
    <item id="cover" href="cover.html" media-type="application/xhtml+xml"/>
{items}
  </manifest>
  <spine>
    <itemref idref="cover"/>
{spine}
  </spine>
</package>
"""
    path = OUT_DIR / f"{DICT_NAME}.opf"
    path.write_text(opf, encoding="utf-8")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-compile", action="store_true")
    ap.add_argument("--sample", type=int, metavar="N",
                    help="quick test build with only every N-th entry")
    args = ap.parse_args()
    t0 = time.time()
    conn = pldict.connect()

    entries = []                                  # [lemma, pos, html, set(forms)]
    by_lemma = defaultdict(list)                  # lemma_lc -> [entry index]
    for lemma, lemma_lc, pos, js, source in conn.execute(
            "SELECT lemma, lemma_lc, pos, entry_json, source FROM entries ORDER BY lemma_lc, pos"):
        ent = json.loads(js)
        if not ent.get("senses"):
            continue
        if args.sample and hash(lemma_lc) % args.sample and lemma_lc not in ("pies", "dom", "zrobić"):
            continue
        by_lemma[lemma_lc].append(len(entries))
        entries.append([lemma, pos, entry_html(ent, source), set()])

    n_forms = 0
    for form, lemma_lc, pos in conn.execute("SELECT form, lemma_lc, pos FROM inflections"):
        idxs = by_lemma.get(lemma_lc)
        if not idxs:
            continue
        for i in pldict.pick_compatible(pos, idxs, key=lambda i: entries[i][1]):
            if form != entries[i][0].lower():
                entries[i][3].add(form)
                n_forms += 1

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)
    files = []
    for n, start in enumerate(range(0, len(entries), ENTRIES_PER_FILE)):
        chunk = [(e[0], e[2], sorted(e[3])) for e in entries[start:start + ENTRIES_PER_FILE]]
        fn = f"content_{n:03d}.html"
        write_xhtml(OUT_DIR / fn, chunk)
        files.append(fn)
    opf = write_opf(files, len(entries), n_forms)
    print(f"{len(entries):,} entries, {n_forms:,} inflected forms → {OUT_DIR} "
          f"({time.time() - t0:.0f}s)")

    if args.no_compile:
        return
    kg = find_kindlegen()
    if not kg:
        sys.exit("kindlegen not found — install Kindle Previewer: brew install --cask kindle-previewer")
    print(f"Compiling with {kg} (this can take a long time for a dictionary this size)…")
    t1 = time.time()
    r = subprocess.run([kg, opf.name, "-c0", "-dont_append_source", "-o", f"{DICT_NAME}.mobi"],
                       cwd=OUT_DIR, capture_output=True, text=True)
    log = OUT_DIR / "kindlegen.log"
    log.write_text(r.stdout + r.stderr, encoding="utf-8")
    mobi = OUT_DIR / f"{DICT_NAME}.mobi"
    if mobi.exists():
        print(f"→ {mobi} ({mobi.stat().st_size / 1e6:.0f} MB, {(time.time() - t1) / 60:.0f} min); "
              f"warnings/errors in {log}")
    else:
        print(f"kindlegen produced no .mobi (exit {r.returncode}); see {log}")
        print("\n".join(r.stdout.splitlines()[-15:]))
        sys.exit(1)


if __name__ == "__main__":
    main()
