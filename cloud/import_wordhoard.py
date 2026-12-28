"""Build the A1–B2 subset and incremental course migration from Wordhoard v0.1.0."""
import argparse
import csv
import hashlib
import re
import sqlite3
from io import TextIOWrapper
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from noun_data import full_noun_cards
from learning_data import _VERBS, _PERSON_IDS, build_verb_tables

DATA = ROOT / "data"
SUBSET = ROOT / "web" / "wordhoard" / "wordhoard-a1-b2.csv"
NON_NOUNS = SUBSET.with_name("non-nouns-a1-b2.csv")
WORD_TYPES = {
    "VERB": ("verb", "动词原形"), "ADJ": ("adj", "形容词原形"), "ADV": ("adv", "副词"),
    "ADP": ("prep", "介词"), "PRON": ("pron", "代词"), "DET": ("det", "限定词"),
    "CONJ": ("conj", "连词"),
}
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


def non_noun_cards(levels, existing):
    seen = {card[0] for card in existing}
    with NON_NOUNS.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            level, pos, word = row["level"], row["pos"], row["lemma"]
            english, example = row["english"], row["example"]
            if pos not in WORD_TYPES or level not in levels.get((pos, word.lower()), ()):
                raise ValueError(f"Unknown Wordhoard entry: {row}")
            category, label = WORD_TYPES[pos]
            card_id = f"wh.{category}.{word.lower()}.meaning"
            if card_id in seen:
                raise ValueError(f"Duplicate card: {card_id}")
            seen.add(card_id)
            cloze, hits = re.subn(rf"\b{re.escape(word)}\b", "___", example)
            if hits != 1 or not english.strip():
                raise ValueError(f"Expected an English gloss and one target in the example: {row}")
            prompt = f"写出德语{label}。"
            if category in {"prep", "conj", "pron", "det"}:
                prompt = f"根据英文意思填入{label}。\n{cloze}"
            yield (card_id, category, english, word, prompt, word, "", "", "正常题型", level)


def graded_verbs(cards):
    meanings = {c[3]: (c[2], c[-1]) for c in cards if c[1] == "verb"}
    verbs = {}
    with (DATA / "wordhoard-verb-forms.csv").open(encoding="utf8", newline="") as source:
        for row in csv.DictReader(source):
            lemma = row["lemma"]
            if lemma in verbs or lemma in _VERBS or not all(row.values()):
                raise ValueError(f"Duplicate or incomplete verb: {lemma}")
            present, past = (", ".join(row[f"{t}_{p}"] for p in _PERSON_IDS) for t in ("pres", "past"))
            verbs[lemma] = (meanings[lemma][0], present, past, row["auxiliary"], row["participle"])
    if missing := meanings.keys() - verbs.keys() - _VERBS.keys():
        raise ValueError(f"Missing conjugations: {sorted(missing)}")
    drills, features, _ = build_verb_tables(verbs)
    # The 12 original verbs already have cards and may have learner history.
    original, _, _ = build_verb_tables(_VERBS)
    return ([(*c, *features[c[0]], "正常题型", meanings[c[3]][1]) for c in drills],
            [(c[0], meanings[c[3]][1]) for c in original if c[3] in meanings])


def complete_nouns(cards, forms):
    """Pair every graded noun with its meaning, article, and attested plurals."""
    articles = {c[3]: (c[5], c[-1]) for c in cards if c[8] == "只填冠词"}
    articles.update(Tag=("der", "A1"), Monat=("der", "A1"))
    existing = {c[0]: c for c in cards}
    with (DATA / "wordhoard-noun-glosses.csv").open(encoding="utf8", newline="") as source:
        glosses = {}
        for row in csv.DictReader(source):
            word, gloss = row["lemma"], row["english"].strip()
            if not gloss or word in glosses or word not in articles:
                raise ValueError(f"Invalid noun gloss: {row}")
            glosses[word] = gloss
    # These dictionary headwords inflect after a definite article.
    weak = set("Angeklagter Angestellter Beamter Dritter Gefangener Geschworener Irrer Kurzer "
               "Polizeibeamter Rechter Schwarzer Toter Verdächtiger Vorsitzender".split())
    # Select the plural for the sense being taught when the source merges homographs.
    plurals = dict(Tag="Tage", Monat="Monate", Gesicht="Gesichter", Mutter="Mütter",
                   Star="Stars", Feld="Felder", Gast="Gäste", Glas="Gläser", Rad="Räder",
                   Rand="Ränder", Sack="Säcke", Staat="Staaten", Sturm="Stürme", Ton="Töne",
                   Alternative="Alternativen", Bär="Bären", Weise="Weisen", Burg="Burgen",
                   Praxis="Praxen", Land="Länder", Mann="Männer", Regal="Regale", Geist="Geister",
                   Faden="Fäden", Tisch="Tische", Kasten="Kästen", Briefkasten="Briefkästen",
                   Möbel="Möbel", Medium="Medien", Media="Mediae", Bau="Bauten", Hahn="Hähne",
                   Schilling="Schilling|Schillinge", Licht="Lichter", Thema="Themen", Druck="Drücke")
    additions, updates = [], []
    for word, (article, level) in sorted(articles.items()):
        prefix = "wh.noun." + word.lower()
        stem = word[:-1] if word in weak else "Innere" if word == "Inneres" else word
        singular = f"{article} {stem}"
        old = existing.get(prefix + ".meaning")
        english = old[2] if old else glosses[word]
        plural = plurals.get(word, forms.get((word, "bareplural")))
        if word in weak:
            plural = stem + "n"
        pairs = [
            (".article", "", stem, "只填主格单数定冠词。", article, "只填冠词"),
            (".meaning", english, singular, "写出德语名词，包含主格单数定冠词。", singular, "正常题型"),
        ]
        if plural:
            full = "|".join("die " + p for p in plural.split("|"))
            pairs.extend([
                (".bareplural", "", stem, "只填主格复数名词。", plural, "只填复数"),
                (".plural", english, singular, f"写出 {stem} 的主格复数，包含定冠词。", full, "正常题型"),
            ])
        for suffix, cue, german, prompt, answer, mode in pairs:
            key = prefix + suffix
            prior = existing.get(key)
            if not prior:
                additions.append((key, "noun", cue, german, prompt, answer, "", "", mode, level))
            elif (prior[3], prior[5]) != (german, answer):
                # Update only unchanged seed data, preserving IDs, edits and attempts.
                updates.append(f"UPDATE cards SET german='{german}',answer='{answer}' "
                               f"WHERE id='{key}' AND german='{prior[3]}' AND answer='{prior[5]}';")
    return additions, updates


def other_course_cards():
    # Supplement the standalone umbrella example, which has no Wordhoard level.
    sql = ["""INSERT INTO cards VALUES
('example-umbrella.article','noun','','Regenschirm','只填主格单数定冠词。','der','','','只填冠词'),
('example-umbrella.bareplural','noun','','Regenschirm','只填主格复数名词。','Regenschirme','','','只填复数'),
('example-umbrella.plural','noun','umbrella','der Regenschirm','写出 Regenschirm 的主格复数，包含定冠词。','die Regenschirme','','','正常题型');"""]
    # Retain upstream levels for existing cloze cards. The three beginner phrases
    # are local estimates, since the imported idiom list starts at A2.
    levels = [("phrase:" + k, "A1") for k in ("question", "pause", "mistake")]
    with (DATA / "german_all_prepositions_combined.csv").open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if row["Level"] in {"A1", "A2", "B1", "B2"}:
                levels.append(("german-prepositions-anki:" + row["Rank"], row["Level"]))
    return sql, levels


def build():
    with SUBSET.open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    levels = {}
    nouns = {}
    for r in rows:
        word = r["lemma"]
        pos = "CONJ" if r["pos"] in {"CCONJ", "SCONJ"} else r["pos"]
        key = (pos, word.lower())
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

    extra = list(non_noun_cards(levels, cards))
    drills, original_levels = graded_verbs(cards + extra)
    noun_additions, updates = complete_nouns(cards, forms)
    write_migration("0004_wordhoard.sql", cards, [
        "CREATE TABLE card_levels (card TEXT PRIMARY KEY REFERENCES cards(id) ON DELETE CASCADE, level TEXT NOT NULL);",
        "CREATE INDEX card_levels_by_level ON card_levels(level, card);"])
    write_migration("0005_non_nouns.sql", extra, [])
    write_migration("0006_verb_drills.sql", drills, [
        "CREATE INDEX cards_verb_filters ON cards(tense, person, id) WHERE category='verb';"
    ], original_levels)
    other, phrase_levels = other_course_cards()
    write_migration("0007_noun_practice.sql", noun_additions, updates + other, phrase_levels)
    export_practice()
    print(f"{len(noun_additions)} additional noun cards")
    print(f"{len(drills)} new conjugations; {len(original_levels)} existing conjugations graded")
    print(f"{len(rows)} source entries; {len(cards)} original cards and {len(extra)} non-noun cards")


def export_practice():
    """Export the same graded entries learners see, including the original course."""
    db = sqlite3.connect(":memory:")
    try:
        for path in sorted((ROOT / "cloud/migrations").glob("*.sql")):
            db.executescript(path.read_text(encoding="utf8"))
        with NON_NOUNS.open(encoding="utf-8-sig", newline="") as source:
            examples = {(WORD_TYPES[r["pos"]][0], r["lemma"]): r["example"]
                        for r in csv.DictReader(source)}
        with SUBSET.with_name("practice-a1-b2.csv").open("w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(("level", "category", "german", "english", "article", "plural", "example"))
            for level, category, word, english, plural, prompt, answer in db.execute("""
                SELECT level,c.category,c.german,c.english,p.answer,c.prompt,c.answer
                FROM cards c JOIN card_levels ON card=c.id
                LEFT JOIN cards p ON p.id=substr(c.id,1,length(c.id)-7)||'bareplural'
                WHERE c.english<>'' AND c.tense='' AND c.id NOT LIKE '%.plural'
                ORDER BY level,c.category,c.german,c.id
            """):
                article = word.split()[0] if category == "noun" else ""
                example = examples.get((category, word), "")
                if not example and "___" in prompt:
                    example = prompt.splitlines()[-1].replace("___", answer.split("|")[0])
                writer.writerow((level, category, word, english, article, plural, example))
        persons = ("ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie")
        rows = {}
        for level, word, english, tense, person, answer in db.execute("""
            SELECT level,german,english,tense,person,answer FROM cards JOIN card_levels ON card=id
            WHERE category='verb' AND tense<>'' ORDER BY level,german,cards.rowid
        """):
            rows.setdefault((level, word, english, tense), {})[person] = answer
        with SUBSET.with_name("conjugations-a1-b2.csv").open("w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(("level", "infinitive", "english", "tense", *persons))
            for key, forms in rows.items():
                writer.writerow((*key, *(forms[p] for p in persons)))
    finally:
        db.close()


def write_migration(filename, cards, sql, existing_levels=()):
    def insert(table, rows):
        for i in range(0, len(rows), 80):
            values = [",".join("'" + x.replace("'", "''") + "'" for x in row) for row in rows[i:i + 80]]
            sql.append(f"INSERT INTO {table} VALUES\n(" + "),\n(".join(values) + ");")
    insert("cards", [card[:-1] for card in cards])
    # An administrator may have removed a seed card. Do not recreate deleted cards
    # or leave dangling foreign keys while attaching levels to older material.
    for i in range(0, len(existing_levels), 80):
        values = ",".join("('%s','%s')" % (key.replace("'", "''"), level)
                          for key, level in existing_levels[i:i+80])
        sql.append(f"WITH levels(card, level) AS (VALUES {values}) "
                   "INSERT INTO card_levels SELECT card,level FROM levels JOIN cards ON cards.id=card;")
    insert("card_levels", [(card[0], card[-1]) for card in cards])
    migration = ROOT / "cloud/migrations" / filename
    content = "\n".join(sql) + "\n"
    if not migration.exists() or migration.read_text(encoding="utf8") != content:
        migration.write_text(content, encoding="utf8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="refresh the subset from the release ZIP")
    args = parser.parse_args()
    if args.archive:
        extract(args.archive)
    build()
