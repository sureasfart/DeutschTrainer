"""Application operations shared by the local browser tabs."""
import random
from collections import defaultdict, OrderedDict
from uuid import uuid4

from course import open_store
from grading import CATEGORIES, DIRECTIONS, german_answers, grade, noun_mode
from learning_data import REFERENCE, TENSES, VERB_FEATURES
from reference_pdf import ReferencePDFs


FILTERS = {
    "category": ["全部类型", *CATEGORIES.values()],
    "direction": list(DIRECTIONS.values()),
    "tense": ["全部时态", *TENSES],
    "person": ["全部人称", "ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie"],
    "noun_mode": ["全部题型", "正常题型", "只填冠词", "只填复数"],
}


class Round:
    def __init__(self, library, cards, bilingual):
        self.library = library
        self.cards = cards
        self.index = 0
        self.last_result = None
        self.senses = defaultdict(set)
        self.meanings = defaultdict(set)
        for card in bilingual:
            self.senses[card["german"]].add(card["english"])
            self.meanings[card["category"]].add(card["english"])

    def question(self):
        if self.index >= len(self.cards):
            return None
        card, direction = self.cards[self.index]
        options = []
        cue = card["german"]
        prompt = card["prompt"] or "写出对应的德语。"
        if direction == "en-de":
            cue = card["english"]
            if noun_mode(card) != "正常题型":
                article, space, lemma = card["german"].partition(" ")
                cue = lemma if space and article in ("der", "die", "das") else card["german"]
        elif direction == "de-en":
            pool = sorted(self.meanings[card["category"]] - self.senses[card["german"]])
            if pool:
                options = [card["english"], *random.sample(pool, min(2, len(pool)))]
                random.shuffle(options)
            prompt = "请选择对应的英语释义。" if options else "写出对应的英语释义。"
        return dict(index=self.index, cue=cue, prompt=prompt, options=options,
                    kind=CATEGORIES[card["category"]], direction=DIRECTIONS[direction])

    def answer(self, store, index, response):
        if self.last_result and index == self.index - 1:
            return self.last_result
        if index != self.index or index >= len(self.cards):
            raise ValueError("题目已变更，请重新开始练习。")
        if not response.strip():
            raise ValueError("请先输入答案。")
        card, direction = self.cards[index]
        accepted = [card["english"]] if direction == "de-en" else german_answers(card)
        correct = grade(response, accepted, direction)
        store.record(card["id"], direction, response, correct)
        self.index += 1
        self.last_result = dict(correct=correct, answer=" / ".join(accepted),
                                next=self.question(), stats=store.stats())
        return self.last_result


class WebService:
    def __init__(self, path):
        self.store = open_store(path)
        self.pdfs = ReferencePDFs(path.parent / "reference_pdfs")
        self.rounds = OrderedDict()
        self.imports = OrderedDict()

    @staticmethod
    def remember(cache, value):
        key = uuid4().hex
        cache[key] = value
        if len(cache) > 24:
            cache.popitem(last=False)
        return key

    def state(self):
        s = self.store
        directions = list(DIRECTIONS.values())[:2]
        if s.has_noun_forms():
            if not s.has_bilingual_cards():
                directions = []
            directions.append(DIRECTIONS["de-form"])
        options = {**FILTERS, "direction": directions}
        filters = {}
        for key, values in options.items():
            saved = s.get_preference("practice." + key)
            filters[key] = saved if saved in values else values[0]
        return dict(libraries=s.libraries(), library=s.active_library, theme=s.get_theme(),
                    stats=s.stats(), filters=filters, options=options, sections=list(REFERENCE),
                    categories=CATEGORIES, directions=DIRECTIONS)

    def start_round(self, data):
        s = self.store
        bilingual = s.cards(bilingual_only=True)
        if data.get("review"):
            selection = data["review"]
            cards = [(c, c["direction"]) for c in s.mistakes()
                     if selection == "all" or selection == [c["id"], c["direction"]]]
        else:
            filters = data["filters"]
            for key, values in FILTERS.items():
                if filters.get(key) not in values:
                    raise ValueError("无效的练习条件。")
            for key in FILTERS:
                s.set_preference("practice." + key, filters[key])
            direction = next(k for k, v in DIRECTIONS.items() if v == filters["direction"])
            suffix = {"只填冠词": ".article", "只填复数": ".bareplural"}.get(filters["noun_mode"], "")
            source = s.noun_form_sample(suffix) if direction == "de-form" else bilingual
            groups = defaultdict(list)
            seen = set()
            for card in source:
                category = card["category"]
                if filters["category"] not in ("全部类型", CATEGORIES[category]):
                    continue
                if filters["category"] == "名词" and direction != "de-en":
                    if filters["noun_mode"] not in ("全部题型", noun_mode(card)):
                        continue
                if filters["category"] == "动词" and direction == "en-de":
                    tense, person = VERB_FEATURES.get(card["id"], ("", ""))
                    if filters["tense"] not in ("全部时态", tense) or filters["person"] not in ("全部人称", person):
                        continue
                if direction == "de-en":
                    pair = (card["german"], card["english"])
                    if pair in seen:
                        continue
                    seen.add(pair)
                groups[category].append((card, direction))
            for bucket in groups.values():
                random.shuffle(bucket)
            cards = []
            while groups:
                keys = list(groups)
                random.shuffle(keys)
                for key in keys:
                    cards.append(groups[key].pop())
                    if not groups[key]:
                        del groups[key]
        session = Round(s.active_library, cards, bilingual)
        session.owner = s.owner
        return dict(round=self.remember(self.rounds, session), total=len(cards), question=session.question())

    def check_library(self, library):
        if library != self.store.active_library:
            raise ValueError("当前词库已在其他页面切换，请刷新页面。")

    def dispatch(self, action, data):
        s = self.store
        if action == "state":
            return self.state()
        self.check_library(data.get("library"))
        if action == "switch":
            s.switch_library(data["id"])
        elif action == "create":
            s.create_library(data["name"], seed=data.get("seed", False))
        elif action == "delete-library":
            s.delete_library(s.active_library)
        elif action == "theme":
            s.set_theme(data["theme"])
            return {}
        elif action == "stats":
            return s.stats()
        elif action == "round":
            return self.start_round(data)
        elif action in ("answer", "skip"):
            session = self.rounds.get(data["round"])
            if not session or session.library != s.active_library or session.owner != s.owner:
                raise ValueError("本轮练习已结束，请重新开始。")
            if action == "skip":
                index = data["index"]
                if index == session.index - 1 and session.last_result and session.last_result.get("skipped"):
                    return session.last_result
                if index != session.index or index >= len(session.cards):
                    raise ValueError("题目已变更。")
                session.index += 1
                session.last_result = dict(skipped=True, next=session.question())
                return session.last_result
            return session.answer(s, data["index"], data["response"])
        elif action == "mistakes":
            return s.mistakes()
        elif action == "cards":
            count, offset, rows = s.card_page(data.get("category"), data.get("term", ""),
                                              max(0, int(data.get("offset", 0))), 100)
            return dict(count=count, offset=offset, rows=rows)
        elif action == "save-card":
            return dict(id=s.save_card(data["card"]))
        elif action == "delete-card":
            s.delete_card(data["id"])
            return {}
        elif action == "import":
            plan = self.imports.get(data["token"])
            if not plan:
                raise ValueError("请重新预览 CSV。")
            result = s.apply_import(plan)
            del self.imports[data["token"]]
            return result
        elif action == "reference":
            section = data["section"]
            return dict(table=REFERENCE[section], books=self.pdfs.list_books(section))
        elif action == "delete-pdf":
            self.pdfs.remove(data["section"], data["digest"])
            return {}
        else:
            raise ValueError("未知操作。")
        return self.state()

    def upload(self, kind, library, section, path):
        self.check_library(library)
        if kind == "pdf" and section in REFERENCE:
            digest, added = self.pdfs.add(section, path)
            return dict(digest=digest, added=added)
        if kind == "csv":
            plan = self.store.preview_csv(path)
            return dict(token=self.remember(self.imports, plan), samples=plan["rows"][:5],
                        **{k: plan[k] for k in ("inserts", "updates", "unchanged")})
        raise ValueError("无效的导入类型。")

