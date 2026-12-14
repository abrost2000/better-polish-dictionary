# Better Polish Dictionary — notes for Claude

Polish–English learner dictionary with full inflection coverage. Read `README.md` (overview)
and `PLAN.md` (plan + decisions the owner made) before changing anything.

- The owner is not a programmer: explain in plain terms, do the work, ask before big changes.
- Python stdlib only so far; if a dependency becomes necessary, use `uv` and say why.
- `data/`, `build/`, `dictionary.db` are not in git. Rebuild: `download_data.py` →
  `build_dictionary.py` → `exporters/export_yomitan.py`.
- Gap-filled entries go in `generated/*.jsonl` (one JSON entry per line, same shape as
  `entries.entry_json`, plus `"_source": "claude"` or `"grammar"`), then
  `build_dictionary.py --refresh`. Never edit dictionary.db by hand: it is rebuilt.
- Never put text copied from the owner's books (sentences, passages) into the repo; write
  original example sentences instead.
- Before writing an entry by hand, check Wikisłownik (data/plwiktionary) for the word's Polish
  definition; words with no English source otherwise get a Polish-only 'PL' entry automatically.
- Decisions (PLAN.md): names → grammar-only entries, no descriptions (spoilers); archaic
  Polish → yes, labelled; invented fantasy words → skip.
