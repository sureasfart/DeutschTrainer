"""Generate the versioned cloud seed from distributable course files only."""
from pathlib import Path
import json
import sys

folder = Path(__file__).resolve().parent
sys.path.insert(0, str(folder.parent))
from course import bilingual_pack
from noun_data import noun_cards
from learning_data import study_cards, REFERENCE, VERB_FEATURES
from grading import noun_mode
from storage import FIELDS
from web_service import FILTERS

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

