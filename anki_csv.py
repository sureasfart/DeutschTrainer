"""Read the native CSV export of yuhouzhou/german-prepositions-anki."""

from html.parser import HTMLParser
import re


COLUMNS = {
    "Rank", "Category", "Word", "Synonym", "Preposition", "Case", "Meaning_EN",
    "Example_German", "Example_English", "Level", "Grammar_Notes", "Tags",
}


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in {"br", "p", "div"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"p", "div"}:
            self.parts.append(" ")


def _text(value):
    parser = _PlainText()
    parser.feed(value)
    parser.close()
    return " ".join("".join(parser.parts).split())


def adapt_row(row):
    """Create one cloze with a stable upstream ID and the exact missing text."""
    category = row["Category"].strip()
    rank = row["Rank"].strip()
    prep_prefixes = {"Verb": "V", "Adjective": "A", "Noun": "N"}
    if category in prep_prefixes:
        kind, prefix = "prep", prep_prefixes[category]
        instruction = "根据英文意思填入介词。"
    elif category == "Noun-Verb Idiom":
        kind, prefix = "phrase", "I"
        instruction = "填入例句中缺失的完整搭配片段。"
    else:
        raise ValueError("无法识别此 Anki 搭配题型")
    if not re.fullmatch(prefix + r"-[0-9]+", rank):
        raise ValueError(f"Rank 应使用 {prefix}- 加数字")

    word = _text(row["Word"])
    english = _text(row["Meaning_EN"])
    gap = _text(row["Preposition"])
    sentence = _text(row["Example_German"])
    if rank == "A-063":
        sentence = sentence.replace("gegenüberüber", "gegenüber")
    if not all((word, english, gap, sentence)):
        raise ValueError("Word、Meaning_EN、Preposition 和 Example_German 均须填写")

    pattern = r"(?<!\w)" + re.escape(gap) + r"(?!\w)"
    matches = list(re.finditer(pattern, sentence, re.IGNORECASE))
    if len(matches) != 1:
        raise ValueError("例句必须有一处与 Preposition 字段匹配的完整词或短语")
    match = matches[0]
    cloze = sentence[:match.start()] + "___" + sentence[match.end():]
    answers = list(dict.fromkeys((gap, match.group())))
    headword = word
    if kind == "prep":
        headword = " ".join(filter(None, (word, gap, _text(row["Case"]))))
    return {
        "id": f"german-prepositions-anki:{rank}", "category": kind,
        "english": english, "german": headword, "prompt": f"{instruction}\n{cloze}",
        "answer": "|".join(answers),
    }
