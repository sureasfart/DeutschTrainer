"""Check the deployed SQL data, including the existing verb IDs."""
import csv
from itertools import product
from pathlib import Path
import sqlite3
import unittest


ROOT = Path(__file__).resolve().parents[1]
TENSES = ("Präsens", "Präteritum", "Perfekt", "Plusquamperfekt", "Futur I", "Futur II")
PERSONS = ("ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie")


class GradedDrills(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(":memory:")
        cls.addClassCleanup(cls.db.close)
        cls.db.execute("PRAGMA foreign_keys=ON")
        for migration in sorted((ROOT / "cloud/migrations").glob("*.sql")):
            cls.db.executescript(migration.read_text(encoding="utf8"))

    def test_each_verb_has_the_full_matrix_at_its_level(self):
        levels = {}
        for path in ("data/wordhoard-glosses.csv", "web/wordhoard/non-nouns-a1-b2.csv"):
            with (ROOT / path).open(encoding="utf-8-sig", newline="") as source:
                levels.update((r["lemma"], r["level"]) for r in csv.DictReader(source) if r["pos"] == "VERB")
        expected = {(word, level, tense, person) for word, level in levels.items()
                    for tense, person in product(TENSES, PERSONS)}
        actual = self.db.execute("""
            SELECT german,level,tense,person FROM cards LEFT JOIN card_levels ON card=id
            WHERE category='verb' AND tense<>'' AND answer<>''
        """).fetchall()
        self.assertEqual(len(actual), len(expected))
        self.assertSetEqual(set(actual), expected)
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_forms_and_question_style(self):
        for word, answers in (
            ("abholen", ("holst ab", "holtest ab", "hast abgeholt", "hattest abgeholt",
                         "wirst abholen", "wirst abgeholt haben")),
            ("fahren", ("fährst", "fuhrst", "bist gefahren", "warst gefahren",
                        "wirst fahren", "wirst gefahren sein")),
            ("nachdenken", ("denkst nach", "dachtest nach", "hast nachgedacht", "hattest nachgedacht",
                            "wirst nachdenken", "wirst nachgedacht haben")),
        ):
            for tense, answer in zip(TENSES, answers, strict=True):
                prompt, accepted = self.db.execute("""
                    SELECT prompt,answer FROM cards WHERE german=? AND tense=? AND person='du'
                """, (word, tense)).fetchone()
                self.assertIn(answer, accepted.split("|"))
                self.assertTrue(prompt.startswith("du · "))
                self.assertIn(f"（{tense}） · 动词原形以 {word[0]} 开头。", prompt)
                self.assertTrue(prompt.endswith("按陈述句语序写动词部分，省略主语。"))

    def test_meanings_stay_distinct_from_form_drills(self):
        for category, prompt in (("verb", "写出德语动词原形。"), ("adj", "写出德语形容词原形。")):
            rows = self.db.execute("""
                SELECT DISTINCT prompt,tense,person FROM cards WHERE category=? AND id LIKE 'wh.%.meaning'
            """, (category,)).fetchall()
            self.assertEqual(rows, [(prompt, "", "")])

    def test_every_graded_noun_has_matching_drills(self):
        groups = {}
        for key, level, de, en, answer in self.db.execute("""
            SELECT id,level,german,english,answer FROM cards JOIN card_levels ON card=id
            WHERE id LIKE 'wh.noun.%'
        """):
            stem, kind = key.rsplit(".", 1)
            groups.setdefault((stem, level), {})[kind] = (de, en, answer)
        self.assertEqual(len(groups), 3283)
        for key, items in groups.items():
            with self.subTest(noun=key):
                bare, _, article = items["article"]
                singular, cue, answer = items["meaning"]
                self.assertIn(article, ("der", "die", "das"))
                self.assertEqual(singular, f"{article} {bare}")
                self.assertEqual(answer, singular)
                self.assertTrue(cue.strip())
                self.assertEqual("plural" in items, "bareplural" in items)
                if "plural" in items:
                    word, _, plurals = items["bareplural"]
                    self.assertEqual(word, bare)
                    self.assertEqual(items["plural"], (singular, cue, "|".join(
                        "die " + pl for pl in plurals.split("|"))))
        self.assertEqual(groups["wh.noun.monat", "A1"]["meaning"][0], "der Monat")
        self.assertEqual(groups["wh.noun.tag", "A1"]["bareplural"][2], "Tage")
        self.assertNotIn("plural", groups["wh.noun.gepäck", "A1"])

    def test_all_categories_have_graded_meanings(self):
        actual = set(self.db.execute("""
            SELECT DISTINCT category,level FROM cards JOIN card_levels ON card=id
            WHERE english<>'' AND tense='' AND mode='正常题型'
        """))
        self.assertEqual(actual, set(product(
            ("noun","verb","adj","adv","pron","det","conj","prep","phrase"),
            ("A1","A2","B1","B2"))))

    def test_downloads_match_practice(self):
        exports = ROOT / "web/wordhoard"
        with (exports / "practice-a1-b2.csv").open(encoding="utf-8-sig", newline="") as source:
            entries = list(csv.DictReader(source))
        self.assertCountEqual(
            [(r["level"], r["category"], r["german"], r["english"]) for r in entries],
            self.db.execute("""SELECT level,category,german,english FROM cards JOIN card_levels ON card=id
                WHERE english<>'' AND tense='' AND id NOT LIKE '%.plural'""").fetchall())
        nouns = [r for r in entries if r["category"] == "noun"]
        self.assertEqual(len(nouns), 3283)
        self.assertEqual(sum(bool(r["plural"]) for r in nouns), 3061)
        self.assertTrue(all(r["german"].startswith(r["article"] + " ") for r in nouns))
        self.assertTrue(all("___" not in r["example"] for r in entries))
        with (exports / "conjugations-a1-b2.csv").open(encoding="utf-8-sig", newline="") as source:
            forms = [(r["level"], r["infinitive"], r["tense"], person, r[person])
                     for r in csv.DictReader(source) for person in PERSONS]
        self.assertCountEqual(forms, self.db.execute("""
            SELECT level,german,tense,person,answer FROM cards JOIN card_levels ON card=id
            WHERE category='verb' AND tense<>''""").fetchall())
