#!/usr/bin/env python3
"""Replace the senses of hand-written entries in generated/*.jsonl.

Input (TSV): lemma <TAB> sense | sense | ...   where a sense may start with "(label) ".
    zawidzieć	to envy, to begrudge (archaic) | (archaic) to hate

    python3 processing/fix_entries.py fixes.tsv
Then: python3 build_dictionary.py --refresh
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABEL_RE = re.compile(r"^\(([a-zA-Z ,]+)\)\s+(.*)$")
KNOWN_LABELS = {"archaic", "obsolete", "dated", "rare", "colloquial", "vulgar", "dialectal",
                "literary", "jocular", "humorous", "Old Polish", "regional", "diminutive",
                "historical", "folklore", "scornful", "affectionate"}


def parse_sense(text):
    text = text.strip()
    m = LABEL_RE.match(text)
    if m and all(l.strip() in KNOWN_LABELS for l in m.group(1).split(",")):
        return {"definition_en": m.group(2), "labels": [l.strip() for l in m.group(1).split(",")]}
    return {"definition_en": text}


def main():
    fixes = {}
    for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            lemma, senses = line.split("\t", 1)
            fixes[lemma.strip()] = [parse_sense(s) for s in senses.split("|")]
    done = set()
    for path in sorted((ROOT / "generated").glob("*.jsonl")):
        lines, changed = [], False
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                if e["lemma"] in fixes and e.get("_source") == "claude":
                    e["senses"] = fixes[e["lemma"]]
                    e["checked_against"] = "Wikisłownik"
                    done.add(e["lemma"])
                    changed = True
                lines.append(json.dumps(e, ensure_ascii=False))
        if changed:
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"fixed {len(done)} entries")
    missing = set(fixes) - done
    if missing:
        print("not found:", ", ".join(sorted(missing)))


if __name__ == "__main__":
    main()
