"""Build offline German noun exercises from the bundled nominative forms."""

import csv
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile


def noun_cards() -> list[tuple[str, str, str, str, str, str]]:
    articles = {"m": "der", "f": "die", "n": "das"}
    source = Path(__file__).resolve().parent / "data" / "nouns.csv"
    cards = []
    with source.open(encoding="utf-8", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            lemma = row["lemma"]
            english = row["english"]
            singular = f'{articles[row["gender"]]} {lemma}'
            plural = "|".join(f"die {form}" for form in row["plural"].split("|"))
            card_id = f"noun.{lemma.lower()}"
            cards.append((
                f"{card_id}.singular", "noun", english, singular,
                "写出对应的德语名词，包含主格单数定冠词。", singular,
            ))
            cards.append((
                f"{card_id}.plural", "noun", english, singular,
                f"写出 {lemma} 的主格复数，包含定冠词。", plural,
            ))
            cards.append((
                f"{card_id}.article", "noun", english, singular,
                f"___ {lemma}　只填主格单数定冠词。", articles[row["gender"]],
            ))
            cards.append((
                f"{card_id}.bareplural", "noun", english, singular,
                f"{lemma}　只填复数名词。", row["plural"],
            ))
    return cards


def full_noun_cards():
    """Group homographs since a bare headword cannot distinguish their senses."""
    articles = {"m": "der", "f": "die", "n": "das"}
    words = {}
    archive = Path(__file__).resolve().parent / "data" / "german_nouns_source.zip"
    with ZipFile(archive) as bundle, bundle.open("nouns.csv") as raw, TextIOWrapper(raw, encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        gender_keys = [k for k in reader.fieldnames if k.startswith("genus")]
        plural_keys = [k for k in reader.fieldnames if k.startswith("nominativ plural")
                       and not k.endswith(("schwach", "gemischt"))]
        singular_keys = [k for k in reader.fieldnames if k.startswith("nominativ singular")]
        for row in reader:
            lemma = row["lemma"].strip()
            if not lemma or lemma.startswith("-") or lemma.endswith("-"):
                continue
            genders = {articles[row[k]] for k in gender_keys if row[k] in articles}
            if not genders and not any(any(c.isalpha() for c in row[k]) for k in singular_keys):
                continue
            article_answers, plural_answers = words.setdefault(lemma, (set(), set()))
            article_answers.update(genders)
            for k in plural_keys:
                value = row[k].strip().removeprefix("(die)").strip()
                if any(c.isalpha() for c in value):
                    plural_answers.add(value)
    for lemma, (genders, plurals) in words.items():
        for kind, answers, prompt in (
            ("article", genders, "只填主格单数定冠词。"),
            ("bareplural", plurals, "只填主格复数名词。"),
        ):
            if answers:
                yield (f"de-noun:{lemma}.{kind}", "noun", "", lemma, prompt, "|".join(sorted(answers)))
