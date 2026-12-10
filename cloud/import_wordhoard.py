"""Build the A1–B2 subset and incremental course migration from Wordhoard v0.1.0."""
import argparse
import csv
import hashlib
from io import TextIOWrapper
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from noun_data import full_noun_cards

DATA = ROOT / "data"
SUBSET = ROOT / "web" / "wordhoard" / "wordhoard-a1-b2.csv"
ARCHIVE_SHA = "83837efd46241e7226fc6daaa9d0cc81b57bf746434b8c539049c660d98ba761"


def extract(archive):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA:
        raise ValueError("Expected the official wordhoard-csv-v0.1.0.zip release")
    with ZipFile(archive) as bundle, bundle.open("wordhoard-de.csv") as raw:
        reader = csv.DictReader(TextIOWrapper(raw, encoding="utf8", newline=""))
        with SUBSET.open("w", encoding="utf8", newline="") as out:
            writer = csv.DictWriter(out, reader.fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(r for r in reader if r["cefr_estimate"] in {"A1", "A2", "B1", "B2"})


def build():
    with SUBSET.open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    levels = {}
    nouns = {}
    for r in rows:
        word = r["lemma"]
        key = (r["pos"], word.lower())
        levels.setdefault(key, set()).add(r["cefr_estimate"])
        if r["pos"] == "NOUN":
            noun = word[:1].upper() + word[1:]
            nouns.setdefault(noun, []).append(r)

    forms = {}
    for card_id, _, _, word, _, answers in full_noun_cards():
        if word in nouns:
            kind = card_id.rsplit(".", 1)[1]
            forms[word, kind] = answers
    cards = []
    for word, group in sorted(nouns.items()):
        article = forms.get((word, "article"))
        if not article or any(r["gender"] != article for r in group):
            continue
        level = min(r["cefr_estimate"] for r in group)
        prefix = "wh.noun." + word.lower()
        cards.append((prefix + ".article", "noun", "", word, "只填主格单数定冠词。", article, "", "", "只填冠词", level))
        plurals = forms.get((word, "bareplural"))
        observed = {form for r in group for item in r["forms"].split(";")
                    for form, _, tag in [item.rpartition(":")] if tag == "nom.pl"}
        if plurals and observed.intersection(plurals.split("|")):
            cards.append((prefix + ".bareplural", "noun", "", word, "只填主格复数名词。", plurals, "", "", "只填复数", level))

    with (DATA / "wordhoard-glosses.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            word, pos, level = r["lemma"], r["pos"], r["level"]
            if level not in levels.get((pos, word.lower()), ()):
                raise ValueError(f"Unknown Wordhoard entry: {r}")
            prompt = {"NOUN": "写出德语名词，包含主格单数定冠词。", "VERB": "写出德语动词原形。", "ADJ": "写出德语形容词原形。"}[pos]
            german = f"{forms[word, 'article']} {word}" if pos == "NOUN" else word
            cards.append((f"wh.{pos.lower()}.{word.lower()}.meaning", pos.lower(), r["english"], german, prompt, german, "", "", "正常题型", level))

    sql = ["CREATE TABLE card_levels (card TEXT PRIMARY KEY REFERENCES cards(id) ON DELETE CASCADE, level TEXT NOT NULL);",
           "CREATE INDEX card_levels_by_level ON card_levels(level, card);"]
    def insert(table, rows):
        for i in range(0, len(rows), 80):
            values = [",".join("'" + x.replace("'", "''") + "'" for x in row) for row in rows[i:i + 80]]
            sql.append(f"INSERT INTO {table} VALUES\n(" + "),\n(".join(values) + ");")
    insert("cards", [card[:-1] for card in cards])
    insert("card_levels", [(card[0], card[-1]) for card in cards])
    migration = ROOT / "cloud/migrations/0004_wordhoard.sql"
    migration.write_text("\n".join(sql) + "\n", encoding="utf8", newline="\n")
    print(f"{len(rows)} source entries; {len(cards)} practice cards")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="refresh the subset from the release ZIP")
    args = parser.parse_args()
    if args.archive:
        extract(args.archive)
    build()
