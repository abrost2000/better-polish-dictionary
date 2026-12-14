# Better Polish Dictionary

A Polish–English offline dictionary for learners, with **full inflection coverage**: look up
any form a word takes in a real text (*psa*, *ludzi*, *zrobiłabym*, *wiedźminowi*) and land
on the right entry (*pies*, *człowiek*, *zrobić*, *wiedźmin*), with the grammar of that form
shown (*gen./acc. sg.*, *conditional sg. fem. 1st person*).

Polish nouns have up to 14 case forms and verbs dozens of forms, so a dictionary that only
knows base forms fails you on most words in a novel. This one doesn't.

Formats: **Yomitan** (pop-up dictionary in the browser) and **Kindle**.

Adapted from [better-czech-dictionary](https://github.com/Mycheze/better-czech-dictionary)
by Mycheze, following its porting guide. The design is the same; the code was rewritten
for Polish (see [What differs from the Czech project](#what-differs-from-the-czech-project)).

## What's inside

- **168,000 entries**: 117,000 with English definitions, plus 50,000 rarer words (archaic,
  dialect, diminutives…) with a Polish definition from Wikisłownik, marked **PL**
- **2.4 million inflected forms** linked to their entry, each with its grammatical description
- **Gender** on nouns (masculine personal / animate / inanimate, feminine, neuter, plural-only)
- **Aspect** on verbs, with the aspect partner (*robić* impf. ↔ *zrobić* pf.)
- Usage labels (archaic, colloquial, vulgar…), pronunciation (IPA), short etymologies
- Example sentences from Wiktionary, and from Tatoeba for entries that had none

| Source | What it provides | Licence |
|---|---|---|
| English Wiktionary, via [kaikki.org](https://kaikki.org/dictionary/Polish/) | ~100k entries: definitions, examples, gender, aspect, IPA | CC BY-SA |
| [PoliMorf](http://zil.ipipan.waw.pl/PoliMorf) (SGJP + Morfologik) | form → lemma table, 5.3M forms | BSD-2 |
| [FreeDict pol-eng](https://freedict.org/) | ~14k extra words Wiktionary lacks | see FreeDict |
| [Tatoeba](https://tatoeba.org/) via manythings.org | 53k Polish–English sentence pairs | CC BY 2.0 FR |
| [Wikisłownik](https://pl.wiktionary.org/) (Polish Wiktionary) via kaikki.org | 50k extra words with Polish definitions; reference for checking hand-written entries | CC BY-SA |

**Coverage** on the Witcher saga, after gap-filling (open sources alone in brackets):

| Book | Words | Coverage |
|---|---|---|
| *Ostatnie życzenie* | 73k | **99.2%** (94.5%) |
| *Miecz przeznaczenia* | 89k | **99.5%** (96.1%) |
| *Krew elfów* | 79k | **99.6%** (97.2%) |
| *Czas pogardy* | 84k | **99.5%** (95.7%) |
| *Chrzest ognia* | 88k | **99.3%** (97.1%) |
| *Wieża Jaskółki* | 113k | **99.3%** (96.4%) |
| *Rozdroże kruków* | 55k | **99.0%** (95.9%) |

Non-fiction works too: on *Prawdziwa historia polskiego niewolnictwa* (a history of serfdom,
75k words) coverage went from 95.6% to **97.3%**; the rest is mostly cited historians' names
and the English-language bibliography.

What remains is the Witcher's invented "Elder Speech", invented creatures, sound effects
(*bleblebleeee*) and junk in the ebook files.

## Using it in Yomitan

1. Install [Yomitan](https://yomitan.wiki/) in your browser.
2. Build the dictionary (below), or download the zip from Releases if one is published.
3. Yomitan → Settings → *Dictionaries* → *Import* → choose `build/Polish-English-yomitan.zip`.
   The import takes a few minutes (2 million forms).
4. Settings → *General* → set the language to **Polish**.
5. Hover over a Polish word while holding Shift.

Inflected forms show as a link to the base word with the form's grammar, followed by the
full entry. Yomitan's Anki button can turn any lookup into a flashcard (via AnkiConnect).

## Using it on a Kindle

1. Connect the Kindle by USB and copy `Polish-English.mobi` into its `documents/dictionaries/`
   folder. Kindles from 2024 on don't appear as a drive on a Mac; use the open-source
   [OpenMTP](https://openmtp.ganeshrvel.com/) to copy the file.
   **Without a cable:** the Kindle's web browser can download it. Either open
   `https://github.com/abrost2000/better-polish-dictionary/releases/latest/download/Polish-English.mobi`,
   or serve it from your computer on the home network
   (`python3 -m http.server 8000 --directory build/kindle`, then open
   `http://<computer's IP>:8000/Polish-English.mobi` on the Kindle). The file lands in
   `documents/` rather than `documents/dictionaries/`, and the Kindle still recognises it.
2. Eject, then open a Polish book and long-press a word. In the pop-up, tap the dictionary
   name and choose **Polish-English** (the book must be marked as Polish; most are).

Inflected forms open their base entry (*psa* → *pies*).

Building the Kindle file needs Amazon's `kindlegen`. It is no longer distributed alone;
it ships inside Kindle Previewer. You don't have to install the app, just extract the compiler:

```sh
brew fetch --cask kindle-previewer
pkgutil --expand-full ~/Library/Caches/Homebrew/downloads/*KindlePreviewer4.pkg data/kindle-previewer/expanded
python3 exporters/export_kindle.py      # finds kindlegen there; compiling takes a while
```

On Apple Silicon Macs kindlegen (an Intel program) needs Rosetta 2:
`sudo softwareupdate --install-rosetta --agree-to-license`.

## Building it yourself

Needs only Python 3.10+; no extra packages.

```sh
python3 download_data.py              # ~370 MB into data/
python3 build_dictionary.py           # builds dictionary.db (~1 minute)
python3 exporters/export_yomitan.py   # writes build/Polish-English-yomitan.zip
```

Checking it:

```sh
python3 tools/lookup.py word psa zrobiłabym ludzi
python3 tools/lookup.py coverage some-book.epub     # % of words covered + top missing words
python3 build_dictionary.py --stats
```

## Gap-filling from a book

The open sources miss some words every book uses: diminutives (*kapelusik*), sound verbs
(*zasyczeć*), archaic and dialect forms (*diaboł*, *prosim* = *prosimy*), Sapkowski-style
clitics (*jakeśmy*, *głupiś*), and names. To fill them for a new book:

```sh
python3 processing/find_gaps.py book.epub   # → build/gaps-<book>.json, grouped:
                                            #   known_lemma: real words without a definition
                                            #   name: probable names; unknown: everything else
```

An AI coding agent (or you) then reviews the list and writes:

- word entries (`lemma, pos, English meaning, labels` per line) →
  `python3 processing/add_entries.py words list.tsv generated/<book>.jsonl`
  (gender and aspect are filled in from PoliMorf automatically)
- names, grammar-only (no descriptions, so no spoilers) →
  `python3 processing/add_entries.py names names.tsv generated/<book>-names.jsonl`
- one-off forms (dialect, clitics, ebook typos) → `generated/<book>.forms.tsv`

then `python3 build_dictionary.py --refresh` and re-export.

Two helpers suggest links automatically (review their output before adding it):

- `processing/clitics.py` – archaic personal endings and dialect forms (*jakem*, *pójdziem*)
- `processing/oldspelling.py` – pre-1936 spellings in quotations and old prints
  (*nayniebezpiecznieyszey* → *najniebezpieczniejszej*, *tradycyi* → *tradycji*)

`processing/common_entries.py` generates book-independent entries: Roman numerals II–XXI
(*w XVII wieku*), *XVII-wieczny*-type adjectives, and citation abbreviations (*oprac.*, *nakł.*). Policy: real archaic Polish is
included and labelled; invented fantasy words are skipped. Entries written this way are
tagged **AI** in Yomitan. Book text itself never goes into the repo.

Hand-written entries that also exist in Wikisłownik were checked against its Polish
definitions (996 entries, 2026-12-14); 25 were corrected or completed
(`generated/wikislownik-review-fixes.tsv`, applied with `processing/fix_entries.py`).

So far (seven Witcher books and one history book): 3060 hand-written word entries, 989 names and 813 extra forms.
`processing/clitics.py` suggests the archaic/dialect forms automatically (*jakem*, *strasznieście*, *pójdziem*, *ucieklim*); review its output before adding it.

## How it works

- `build_dictionary.py` reads all sources into one SQLite database, `dictionary.db`:
  an `entries` table (lemma, part of speech, gender, aspect, full entry as JSON) and an
  `inflections` table (form → lemma, with PoliMorf grammar tags).
- Forms are only linked to entries of a matching part of speech, so *najlepszy* goes to the
  adjective *dobry* and not to the surname *Dobry*.
- Entries written during gap-filling are stored in `generated/*.jsonl` (tracked in git), so
  a rebuild from scratch keeps them. `build_dictionary.py --refresh` re-imports them and
  relinks inflections.
- Exporters read only the database. Yomitan gets one full entry per lemma plus a tiny
  "deinflection" entry per form pointing to it.

```
download_data.py          fetch sources into data/
build_dictionary.py       sources → dictionary.db
pldict.py                 shared helpers: lookups, reading EPUBs, grammar-tag descriptions
exporters/export_yomitan.py
exporters/export_kindle.py
tools/lookup.py           look up words, measure coverage of a book
processing/find_gaps.py   list a book's unresolved words, grouped for gap-filling
processing/add_entries.py turn reviewed word/name lists into generated/ entries
generated/                gap-filled entries (JSON lines) and extra forms (.forms.tsv)
PLAN.md                   build plan and decisions
```

## Status

- [x] Core dictionary: Wiktionary + PoliMorf + FreeDict + Tatoeba
- [x] Yomitan export
- [x] Gap-filling from books — done for Witcher 1–6 and *Rozdroże kruków*
- [x] Kindle export

## What differs from the Czech project

- **Inflections:** PoliMorf instead of MorfFlex CZ. PoliMorf has a permissive BSD licence and
  also replaces the separate runtime lemmatizer (Majka), since it already maps every form to
  its lemma.
- **Gap-filling** is done by an AI coding agent working in the repo (the Czech project's
  "agent swarm" route) instead of calls to the DeepSeek API, so no API key is needed.
- No Calibre dependency: EPUBs are read directly.
- No StarDict/KOReader export yet (easy to add if wanted).
- Grammar fields carry over unchanged (both languages are Slavic): gender with the
  masculine personal/animate/inanimate split, and verb aspect with partner.

## Licence

Code: MIT (see `LICENSE`, inherited from the Czech project). The built dictionary contains
Wiktionary and Wikisłownik content and is therefore CC BY-SA; see the source table above for the other data.
