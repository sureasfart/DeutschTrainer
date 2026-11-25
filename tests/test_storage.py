import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from storage import Store


SEED = ("noun.book", "noun", "book", "das Buch", "", "")


class StorageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "learning.sqlite"
        self.store = Store(self.path, [SEED])
        self.addCleanup(lambda: self.store.close())

    def reopen(self):
        self.store.close()
        self.store = Store(self.path, [SEED])

    def test_new_day_resets_totals_but_preserves_directional_misses(self):
        with patch("storage.date") as clock:
            clock.today.return_value = date(2025, 12, 31)
            self.store.record(SEED[0], "en-de", "der Buch", False)
            self.store.record(SEED[0], "de-en", "page", False)
            self.assertEqual(self.store.stats(), {"today": 2, "correct": 0, "pending": 2})
            clock.today.return_value = date(2026, 1, 1)
            self.reopen()
            self.assertEqual(self.store.stats(), {"today": 0, "correct": 0, "pending": 2})
            self.assertEqual(self.store.stats(date(2025, 12, 31))["today"], 2)
            self.assertEqual(len(self.store.mistakes()), 2)
            self.store.record(SEED[0], "en-de", "das Buch", True)
            self.store.record(SEED[0], "de-en", "notebook", False)
            self.assertEqual(self.store.stats(), {"today": 2, "correct": 1, "pending": 1})
            mistake, = self.store.mistakes()
            self.assertEqual((mistake["direction"], mistake["response"], mistake["errors"]),
                             ("de-en", "notebook", 2))

    def test_delete_user_library_isolated_and_persistent(self):
        self.store.record(SEED[0], "en-de", "wrong", False)
        self.store.set_preference("practice.category", "名词")
        own = self.store.create_library("自建题库", seed=True)
        self.store.record(SEED[0], "de-en", "wrong", False)
        self.store.set_preference("practice.category", "动词")
        with self.assertRaises(ValueError):
            self.store.delete_library("default")
        self.store.delete_library(own)
        self.reopen()
        self.assertEqual(self.store.active_library, "default")
        self.assertEqual(self.store.libraries(), [("default", "默认词库")])
        self.assertEqual(self.store.stats(), {"today": 1, "correct": 0, "pending": 1})
        self.assertEqual(self.store.get_preference("practice.category"), "名词")
        self.assertEqual(self.store.mistakes()[0]["direction"], "en-de")
        with closing(sqlite3.connect(self.path)) as db:
            for table in ("cards", "attempts", "preferences", "last_library"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table} WHERE library_id=?",
                                             (own,)).fetchone()[0], 0)
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_deleted_seed_stays_deleted_and_stats_survive_restart(self):
        self.store.record(SEED[0], "de-en", "paper", False)
        self.store.delete_card(SEED[0])
        self.reopen()
        self.assertEqual(self.store.cards(), [])
        self.assertEqual(self.store.stats(), {"today": 1, "correct": 0, "pending": 0})

    def test_libraries_isolate_identical_ids_history_preferences_and_csv(self):
        default = self.store.active_library
        self.store.set_preference("direction", "de-en")
        self.store.record(SEED[0], "de-en", "paper", False)
        source = self.folder / "update.csv"
        source.write_text("id,category,english,german\nnoun.book,noun,novel,der Roman\n", encoding="utf8")
        preview = self.store.preview_csv(source)
        self.assertEqual(preview["updates"], 1)

        other = self.store.create_library("My Book")
        self.assertEqual(self.store.cards(), [])
        self.assertEqual(self.store.get_preference("direction", "ask"), "ask")
        self.assertEqual(self.store.stats(), {"today": 0, "correct": 0, "pending": 0})
        with self.assertRaises(ValueError):
            self.store.apply_import(preview)
        self.assertEqual(self.store.apply_import(self.store.preview_csv(source))["inserts"], 1)
        self.store.record(SEED[0], "en-de", "der Roman", True)
        self.store.set_preference("direction", "en-de")
        self.reopen()
        self.assertEqual(self.store.active_library, other)
        self.assertEqual(self.store.get_preference("direction"), "en-de")
        self.assertEqual(self.store.cards()[0]["english"], "novel")
        self.assertEqual(self.store.stats(), {"today": 1, "correct": 1, "pending": 0})
        with self.assertRaises(ValueError):
            self.store.create_library("my book")
        with self.assertRaises(ValueError):
            self.store.switch_library("missing")
        self.assertEqual(self.store.active_library, other)

        self.store.switch_library(default)
        self.assertEqual(self.store.get_preference("direction"), "de-en")
        self.assertEqual(self.store.mistakes()[0]["response"], "paper")
        self.store.delete_card(SEED[0])
        clone = self.store.create_library("新内置词库", seed=True)
        self.assertEqual(self.store.cards()[0]["german"], "das Buch")
        self.assertEqual([key for key, _ in self.store.libraries()], [default, other, clone])
        self.store.switch_library(other)
        self.assertEqual(self.store.cards()[0]["german"], "der Roman")

    def test_migrates_old_database_without_restoring_removed_seeds(self):
        path = self.folder / "legacy.sqlite"
        with sqlite3.connect(path) as db:
            db.executescript("""
                CREATE TABLE settings (key TEXT PRIMARY KEY);
                INSERT INTO settings VALUES ('seeded');
                CREATE TABLE cards (
                    id TEXT PRIMARY KEY NOT NULL, category TEXT NOT NULL, english TEXT NOT NULL,
                    german TEXT NOT NULL, prompt TEXT NOT NULL, answer TEXT NOT NULL);
                CREATE TABLE attempts (
                    attempt_id INTEGER PRIMARY KEY, card_id TEXT REFERENCES cards(id) ON DELETE SET NULL,
                    direction TEXT NOT NULL, response TEXT NOT NULL, correct INTEGER NOT NULL,
                    local_day TEXT NOT NULL);
                CREATE INDEX practice_pairs ON attempts(card_id,direction,attempt_id);
                CREATE INDEX practice_days ON attempts(local_day);
                INSERT INTO cards VALUES ('custom','noun','edited term','das Wort','hint','das Wort');
            """)
            db.executemany("INSERT INTO attempts VALUES (?,?,?,?,?,?)", [
                (3, None, "en-de", "old response", 1, date.today().isoformat()),
                (7, "custom", "de-en", "bad sense", 0, date.today().isoformat()),
            ])
        db.close()
        for _ in range(2):
            migrated = Store(path, [SEED])
            try:
                self.assertEqual(migrated.libraries(), [("default", "默认词库")])
                self.assertEqual(migrated.active_library, "default")
                self.assertEqual([tuple(c.values()) for c in migrated.cards()],
                                 [("custom", "noun", "edited term", "das Wort", "hint", "das Wort")])
                self.assertEqual(migrated.stats(), {"today": 2, "correct": 1, "pending": 1})
                self.assertEqual(migrated.mistakes()[0]["response"], "bad sense")
            finally:
                migrated.close()
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("SELECT attempt_id FROM attempts ORDER BY attempt_id").fetchall(), [(3,), (7,)])
        db.close()

    def test_open_windows_keep_their_own_library_and_anki_import_target(self):
        second = Store(self.path, [SEED])
        self.addCleanup(second.close)
        source = self.folder / "anki.csv"
        source.write_text("Rank,Category,Word,Synonym,Preposition,Case,Meaning_EN,Example_German,"
                          "Example_English,Level,Grammar_Notes,Tags\n"
                          "V-1,Verb,warten,,auf,Akk.,to wait for,Ich warte auf den Bus.,"
                          "I wait for the bus.,A1,,\n", encoding="utf-8-sig")
        preview = self.store.preview_csv(source)
        new_id = second.create_library("Anki-only")
        self.assertEqual(self.store.active_library, "default")
        self.assertEqual(self.store.apply_import(preview)["inserts"], 1)
        self.store.set_preference("mode", "typing")
        self.assertEqual(second.cards(), [])
        self.assertEqual(second.get_preference("mode"), "")
        second.set_preference("mode", "choice")
        second.apply_import(second.preview_csv(source))
        card, = second.cards()
        self.assertEqual(card["answer"], "auf")
        self.assertIn("Ich warte ___ den Bus.", card["prompt"])
        second.record(card["id"], "en-de", "in", False)
        self.assertEqual(second.preview_csv(source)["unchanged"], 1)
        self.assertEqual(self.store.stats()["pending"], 0)
        self.reopen()
        self.assertEqual(self.store.active_library, new_id)
        self.assertEqual(self.store.get_preference("mode"), "choice")
        self.store.switch_library("default")
        self.assertEqual(self.store.get_preference("mode"), "typing")
        self.assertEqual(second.mistakes()[0]["id"], card["id"])

    def test_failed_bulk_write_rolls_back_earlier_rows(self):
        csv_path = self.folder / "words.csv"
        csv_path.write_text("id,category,english,german\n"
                            "noun.book,noun,books,die Bücher\n"
                            "noun.milk,noun,milk,die Milch\n", encoding="utf-8-sig")
        preview = self.store.preview_csv(csv_path)
        self.assertEqual((preview["updates"], preview["inserts"]), (1, 1))
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute("""CREATE TRIGGER reject_insert BEFORE INSERT ON cards
                              WHEN NEW.id = 'noun.milk'
                              BEGIN SELECT RAISE(ABORT, 'test write failure'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                self.store.apply_import(preview)
            self.reopen()
            self.assertEqual([card["english"] for card in self.store.cards()], ["book"])
            with db:
                db.execute("DROP TRIGGER reject_insert")
            self.store.apply_import(preview)
            self.assertEqual(self.store.preview_csv(csv_path)["unchanged"], 2)
        finally:
            db.close()
