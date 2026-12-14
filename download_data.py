#!/usr/bin/env python3
"""Download the source data into data/ (about 370 MB). Safe to re-run: existing files are skipped.

    python3 download_data.py
"""
import re
import tarfile
import urllib.request
import zipfile
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
UA = {"User-Agent": "Mozilla/5.0 (polish-dictionary build script)"}


def get(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        print(f"  have {dest.relative_to(DATA.parent)}")
        return dest
    print(f"  fetching {url}")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req) as r, open(dest.with_suffix(".part"), "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    dest.with_suffix(".part").rename(dest)
    return dest


def latest(listing_url, pattern):
    req = urllib.request.Request(listing_url, headers=UA)
    page = urllib.request.urlopen(req).read().decode("utf-8", "ignore")
    found = sorted(set(re.findall(pattern, page)))
    if not found:
        raise SystemExit(f"Nothing matching {pattern} at {listing_url}")
    return found[-1]


def main():
    print("Wiktionary (kaikki.org)")
    get("https://kaikki.org/dictionary/Polish/kaikki.org-dictionary-Polish.jsonl.gz",
        DATA / "kaikki/kaikki-polish.jsonl.gz")

    print("PoliMorf (SGJP)")
    name = latest("https://download.sgjp.pl/morfeusz/current/", r"polimorf-\d{8}\.tab\.gz")
    get(f"https://download.sgjp.pl/morfeusz/current/{name}", DATA / "polimorf" / name)

    print("FreeDict pol-eng")
    ver = latest("https://download.freedict.org/dictionaries/pol-eng/", r"\d{4}\.\d\d\.\d\d")
    src = get(f"https://download.freedict.org/dictionaries/pol-eng/{ver}/"
              f"freedict-pol-eng-{ver}.src.tar.xz", DATA / "freedict/freedict-pol-eng.src.tar.xz")
    if not (DATA / "freedict/pol-eng/pol-eng.tei").exists():
        with tarfile.open(src) as t:
            t.extractall(DATA / "freedict", filter="data")

    print("Wikisłownik / Polish Wiktionary (kaikki.org)")
    get("https://kaikki.org/plwiktionary/raw-wiktextract-data.jsonl.gz",
        DATA / "plwiktionary/raw-wiktextract-data.jsonl.gz")

    print("Tatoeba pol-eng (manythings.org)")
    z = get("https://www.manythings.org/anki/pol-eng.zip", DATA / "tatoeba/pol-eng.zip")
    if not (DATA / "tatoeba/pol.txt").exists():
        with zipfile.ZipFile(z) as zf:
            zf.extract("pol.txt", DATA / "tatoeba")
    print("Done. Next: python3 build_dictionary.py")


if __name__ == "__main__":
    main()
