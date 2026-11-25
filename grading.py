"""Shared grading rules for desktop and browser practice."""
import unicodedata

CATEGORIES = {"noun": "名词", "verb": "动词", "prep": "介词", "phrase": "固定搭配"}
DIRECTIONS = {"en-de": "英语 → 德语", "de-en": "德语 → 英语", "de-form": "德语词形"}


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def german_answers(card):
    return [a.strip() for a in (card["answer"] or card["german"]).split("|") if a.strip()]


def noun_mode(card):
    if card["category"] == "noun":
        if card["id"].endswith(".article") or card["answer"].strip() in ("der", "die", "das"):
            return "只填冠词"
        if card["id"].endswith(".bareplural") or "只填复数" in card["prompt"]:
            return "只填复数"
    return "正常题型"


def grade(answer, accepted, direction):
    value = normalized(answer)
    allowed = [normalized(a) for a in accepted]
    if direction == "de-en":
        return value.casefold() in [a.casefold() for a in allowed]
    return value in allowed
