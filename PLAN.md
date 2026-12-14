# Polish–English Offline Dictionary — Build Plan

Modelled on [better-czech-dictionary](https://github.com/Mycheze/better-czech-dictionary)
and its porting guide (`docs/PORTING.md`, German/Dutch build prompts).
Goal: look up **any inflected Polish form** (e.g. *wiedźminowi* → *wiedźmin*) and get an
English definition, in **Yomitan** (browser) and on **Kindle**.

## Research results (2026-12-13)

| Piece | Source | Size | Licence |
|---|---|---|---|
| Main definitions | kaikki.org English-Wiktionary Polish extract (Oct 2026) | 200k entries, ~96k lemmas with real definitions | CC BY-SA |
| Second word list | FreeDict pol-eng (2026.12.07, TEI) | small, gap-filler | GPL/CC |
| Example sentences | Tatoeba pol-eng (manythings.org) | 53k sentence pairs | CC BY |
| **Inflection table** | **PoliMorf** (SGJP + Morfologik, Nov 2026) | 8.5M rows, 5.35M distinct forms | BSD-2 |
| Runtime lemmatizer | not needed separately: PoliMorf itself is the form→lemma map | — | — |

Polish is a near-ideal port: Czech grammar fields (gender incl. masculine
personal/animate/inanimate, verb aspect + aspect partner) carry over unchanged, and
PoliMorf plays exactly the role MorfFlex plays for Czech, with a freer licence.

**Feasibility test on *Ostatnie życzenie* (73k words):** Wiktionary + PoliMorf alone
resolve **94.5% of all words** before any gap-filling. Of the remaining 1,395 distinct
forms, most are character/place names (Geralt, Yennefer, Cintra…), Elder Speech
(*dhun*, *seidhe*), ebook-watermark junk, and a smaller set of real Polish words
missing a Wiktionary definition (*czarodziejka*, *elfka*, *królewna*…).

## Design (kept from the Czech project)

- **SQLite database** (`dictionary.db`) is the single source of truth.
  - `entries`: lemma, pos, gender, aspect, aspect_pair, entry_json, source, confidence
  - `inflections`: form → lemma (from PoliMorf + Wiktionary `forms`)
  - `tatoeba_sentences`: Polish/English pairs, attached as examples
- **Exporters** read only the database:
  - Yomitan: ZIP of JSON term banks; inflected forms point to their lemma
  - Kindle: OPF/XHTML with `<idx:infl>` so every form resolves to one entry, compiled
    with kindlegen (from Amazon's Kindle Previewer)
- **Gap-filling**: process a book → list words that don't resolve → filter noise →
  Claude (in Claude Code, no external API account) writes entries for the real gaps →
  stored with `source='claude'`, lower confidence → PoliMorf forms re-linked.

## Differences from the Czech version

- No DeepSeek API: entries are written by Claude in-session (privacy, no extra account).
- No Calibre: EPUBs are read directly with Python's built-in zip support.
- No StarDict/KOReader export (not needed; easy to add later).
- Polish alphabet: ą ć ę ł ń ó ś ź ż.
- PoliMorf tags (`subst:sg:gen:m1` etc.) → human-readable grammar on the entry.

## Steps

1. **Core import** — `build_dictionary.py`: Wiktionary, FreeDict, Tatoeba, PoliMorf → DB.
2. **Lookup/coverage tool** — `tools/lookup.py`: look up a word; measure a book's coverage.
3. **Yomitan export** → you test it in the browser (first usable result).
4. **Witcher gap-fill** — `processing/process_book.py` + Claude-written entries.
5. **Kindle export** — needs Kindle Previewer installed (asks first).

## Installs

- Python packages only via `uv`, inside this folder.
- Kindle Previewer (`brew install --cask kindle-previewer`) at step 5 — closed-source
  Amazon app, the only practical source of kindlegen today. Will confirm before installing.
- Data: ~200 MB in `data/` (already downloaded).

## Decisions

- 2026-12-13 — Names found in books: **grammar only** (e.g. "Geralta → Geralt, name,
  genitive"), no descriptions, to avoid spoilers.
- 2026-12-13 — Rare words: write entries for **real archaic Polish** (tagged archaic);
  **skip invented fantasy words** (Elder Speech etc.).
- 2026-12-14 — Added Wikisłownik: Polish-only definitions (marked PL) for ~50k words with no
  English source; hand-written entries checked against it (25 of 996 fixed).
- 2026-12-14 — Non-fiction (history of serfdom): added Roman numerals, citation abbreviations,
  old-spelling helper, ~170 historical terms. Names still grammar-only (owner didn't ask for IDs).
- 2026-12-14 — Owner: push everything to GitHub automatically when a piece of work is done.
