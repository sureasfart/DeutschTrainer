"""Generate the versioned cloud seed from distributable course files only."""
from pathlib import Path
import csv
import json
import sys

folder = Path(__file__).resolve().parent
sys.path.insert(0, str(folder.parent))
from anki_csv import adapt_row
from noun_data import noun_cards
from learning_data import study_cards, REFERENCE, TENSES, VERB_FEATURES

FIELDS = ("id", "category", "english", "german", "prompt", "answer")
FILTERS = {
    "category": ["全部类型", "名词", "动词", "介词", "固定搭配"],
    "direction": ["英语 → 德语", "德语 → 英语", "德语词形"],
    "tense": ["全部时态", *TENSES],
    "person": ["全部人称", "ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie"],
    "noun_mode": ["全部题型", "正常题型", "只填冠词", "只填复数"],
}


def bilingual_pack():
    folder = Path(__file__).resolve().parents[1] / "data"
    for name in ("german_all_prepositions_combined.csv", "import_example.csv"):
        with (folder / name).open(encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                if "Rank" in row:
                    row = adapt_row(row)
                yield tuple(row[field] for field in FIELDS)


def noun_mode(card):
    if card["category"] == "noun":
        if card["id"].endswith(".article") or card["answer"].strip() in ("der", "die", "das"):
            return "只填冠词"
        if card["id"].endswith(".bareplural") or "只填复数" in card["prompt"]:
            return "只填复数"
    return "正常题型"


def quote(value):
    return "'" + value.replace("'", "''") + "'"

rows = [*noun_cards(), *study_cards(), *bilingual_pack()]
assert len(rows) == len({r[0] for r in rows}) == 1077
lines = []
for row in rows:
    values = (*row, *VERB_FEATURES.get(row[0], ("","")), noun_mode(dict(zip(FIELDS,row))))
    lines.append("INSERT INTO cards VALUES (" + ",".join(map(quote,values)) + ");")
(folder/"migrations/0002_course.sql").write_text("\n".join(lines)+"\n",encoding="utf8")
(folder/"reference.json").write_text(json.dumps({"tables":REFERENCE,"filters":FILTERS},ensure_ascii=False),encoding="utf8")

