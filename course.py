"""Shared offline course data and database entry point."""
import csv
import os
from pathlib import Path

from anki_csv import adapt_row
from learning_data import study_cards
from noun_data import full_noun_cards, noun_cards
from storage import FIELDS, Store


def database_path():
    base = os.environ.get("LOCALAPPDATA")
    folder = Path(base) if base else Path.home() / ".local" / "share"
    return folder / "DeutschTrainer" / "trainer.sqlite3"


def bilingual_pack():
    folder = Path(__file__).resolve().parent / "data"
    for name in ("german_all_prepositions_combined.csv", "import_example.csv"):
        with (folder / name).open(encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                if "Rank" in row:
                    row = adapt_row(row)
                yield tuple(row[field] for field in FIELDS)


def open_store(path):
    cards = [*noun_cards(), *study_cards()]
    parents = {}
    for card_id, category, *_ in cards:
        if category == "verb":
            _, lemma, tense, person = card_id.split(":")
            if tense in {"plup", "fut1", "fut2"}:
                parents[card_id] = f"verb:{lemma}:perf:{person}"
        elif category == "noun":
            base, kind = card_id.rsplit(".", 1)
            if kind in {"article", "bareplural"}:
                parents[card_id] = base + (".singular" if kind == "article" else ".plural")
    store = Store(path, cards, expansion_parents=parents)
    try:
        store.install_course_data(bilingual_pack(), full_noun_cards())
    except Exception:
        store.close()
        raise
    return store
