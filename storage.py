"""Local vocabulary, practice history, and transactional CSV imports."""

import csv
import json
import sqlite3
import uuid
from collections import defaultdict
from datetime import date
from pathlib import Path

import anki_csv


FIELDS = ("id", "category", "english", "german", "prompt", "answer")
REQUIRED = ("category", "english", "german")
CATEGORIES = {"noun", "verb", "prep", "phrase", "adj"}
DIRECTIONS = {"en-de", "de-en", "de-form"}
NOUN_FORMS_LIBRARY = "de-noun-forms"

WRITE_CARD = """
    INSERT INTO cards (library_id, id, category, english, german, prompt, answer)
    VALUES (:library_id, :id, :category, :english, :german, :prompt, :answer)
    ON CONFLICT(library_id, id) DO UPDATE SET
        category=excluded.category, english=excluded.english, german=excluded.german,
        prompt=excluded.prompt, answer=excluded.answer
"""


def _normalize(values):
    card = {
        field: str(values[field]).strip() if values.get(field) is not None else ""
        for field in FIELDS
    }
    for field in REQUIRED:
        form_card = (field == "english" and card["category"] == "noun"
                     and card["id"].endswith((".article", ".bareplural"))
                     and card["answer"] and card["prompt"])
        if not card[field] and not form_card:
            raise ValueError(f"{field} 不能为空")
    if card["category"] not in CATEGORIES:
        raise ValueError("category 必须是 noun、verb、prep、phrase 或 adj")
    if card["answer"] and not any(part.strip() for part in card["answer"].split("|")):
        raise ValueError("多个答案之间可以用 | 分隔，请至少填写一个有效答案")
    return card


def _identity(card):
    # A single verb may have multiple prompts for different grammatical forms.
    return tuple(card[field] for field in ("category", "english", "german", "prompt"))


class Store:
    def __init__(self, path, seeds=(), *, expansion_parents=None):
        self.path = None if str(path) == ":memory:" else Path(path).resolve()
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seeds = tuple(seeds)
        self._db = sqlite3.connect(path, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.create_function("casefold", 1, str.casefold)
        try:
            self._db.execute("PRAGMA foreign_keys = ON")
            with self._db:
                self._db.execute("BEGIN IMMEDIATE")
                version = self._db.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    self._initialize_libraries()
                elif version != 1:
                    raise ValueError("词库数据版本较新，请使用相应版本的程序打开")
                self._db.execute("CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                if expansion_parents:
                    self._upgrade_practice_cards(expansion_parents)
                self._active = self._db.execute("SELECT library_id FROM last_library").fetchone()[0]
        except Exception:
            self._db.close()
            raise

    def _upgrade_practice_cards(self, parents):
        if self._db.execute("SELECT 1 FROM app_settings WHERE key='practice_expansion_1'").fetchone():
            return
        for row in self._seeds:
            if row[0] not in parents:
                continue
            # Extend only libraries that still contain this built-in word and sense.
            self._db.execute("""
                INSERT INTO cards(library_id,id,category,english,german,prompt,answer)
                SELECT library_id, ?,?,?,?,?,? FROM cards
                WHERE id=? AND category=? AND english=? AND german=?
                ON CONFLICT(library_id,id) DO NOTHING
            """, (*row, parents[row[0]], row[1], row[2], row[3]))
        self._db.execute("INSERT INTO app_settings VALUES ('practice_expansion_1','1')")

    def _initialize_libraries(self):
        legacy = self._db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cards'").fetchone()
        if legacy:
            self._db.execute("ALTER TABLE attempts RENAME TO legacy_attempts")
            self._db.execute("ALTER TABLE cards RENAME TO legacy_cards")
        self._db.execute("CREATE TABLE libraries (id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL UNIQUE COLLATE NOCASE)")
        self._db.execute("INSERT INTO libraries VALUES ('default', '默认词库')")
        self._db.execute("""CREATE TABLE last_library (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1), library_id TEXT NOT NULL REFERENCES libraries(id)
        )""")
        self._db.execute("INSERT INTO last_library VALUES (1, 'default')")
        self._db.execute("""CREATE TABLE preferences (
            library_id TEXT NOT NULL REFERENCES libraries(id), key TEXT NOT NULL, value TEXT NOT NULL,
            PRIMARY KEY(library_id, key)
        )""")
        self._db.execute("""CREATE TABLE cards (
            card_pk INTEGER PRIMARY KEY, library_id TEXT NOT NULL REFERENCES libraries(id),
            id TEXT NOT NULL, category TEXT NOT NULL, english TEXT NOT NULL, german TEXT NOT NULL,
            prompt TEXT NOT NULL, answer TEXT NOT NULL, UNIQUE(library_id, id)
        )""")
        self._db.execute("""CREATE TABLE attempts (
            attempt_id INTEGER PRIMARY KEY, library_id TEXT NOT NULL REFERENCES libraries(id),
            card_pk INTEGER REFERENCES cards(card_pk) ON DELETE SET NULL,
            direction TEXT NOT NULL, response TEXT NOT NULL, correct INTEGER NOT NULL CHECK(correct IN (0, 1)),
            local_day TEXT NOT NULL
        )""")
        if legacy:
            # Row IDs preserve vocabulary order and the attempt sequence of older installations.
            self._db.execute("""INSERT INTO cards (card_pk, library_id, id, category, english, german, prompt, answer)
                SELECT rowid, 'default', id, category, english, german, prompt, answer FROM legacy_cards""")
            self._db.execute("""INSERT INTO attempts (attempt_id, library_id, card_pk, direction, response, correct, local_day)
                SELECT a.attempt_id, 'default', c.card_pk, a.direction, a.response, a.correct, a.local_day
                FROM legacy_attempts a LEFT JOIN cards c ON c.id=a.card_id AND c.library_id='default'""")
            self._db.execute("DROP TABLE legacy_attempts")
            self._db.execute("DROP TABLE legacy_cards")
        else:
            self._seed_library("default")
        self._db.execute("CREATE INDEX practice_pairs ON attempts(library_id, card_pk, direction, attempt_id)")
        self._db.execute("CREATE INDEX practice_days ON attempts(library_id, local_day)")
        self._db.execute("PRAGMA user_version = 1")

    def _seed_library(self, library_id):
        for fields in self._seeds:
            if len(fields) != len(FIELDS):
                raise ValueError("初始词条需要六个字段")
            card = _normalize(dict(zip(FIELDS, fields)))
            if not card["id"]:
                raise ValueError("初始词条缺少固定 id")
            self._db.execute("""INSERT INTO cards (library_id,id,category,english,german,prompt,answer)
                VALUES (:library_id,:id,:category,:english,:german,:prompt,:answer)""",
                {**card, "library_id": library_id})

    def install_course_data(self, bilingual_cards, noun_forms):
        """Install both packs together once, preserving user edits and deletions."""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            if self._db.execute("SELECT 1 FROM app_settings WHERE key='full_course_data_1'").fetchone():
                return
            insert = """INSERT INTO cards(library_id,id,category,english,german,prompt,answer)
                        VALUES (?,?,?,?,?,?,?) ON CONFLICT(library_id,id) DO NOTHING"""
            self._db.executemany(insert, (("default", *row) for row in bilingual_cards))
            self._add_course_library(NOUN_FORMS_LIBRARY, "德语名词 · 冠词与复数")
            self._db.executemany(insert, ((NOUN_FORMS_LIBRARY, *row) for row in noun_forms))
            self._db.execute("INSERT INTO app_settings VALUES ('full_course_data_1','1')")

    def _add_course_library(self, library_id, title):
        name = title
        suffix = 1
        while self._db.execute("SELECT 1 FROM libraries WHERE name=?", (name,)).fetchone():
            suffix += 1
            name = f"{title}（{suffix}）"
        self._db.execute("INSERT INTO libraries VALUES (?, ?)", (library_id, name))

    def install_wordhoard(self, path):
        """Add the four graded packs once, including on older learner databases."""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            if self._db.execute("SELECT 1 FROM app_settings WHERE key='wordhoard_v1'").fetchone():
                return
            for level in ("A1", "A2", "B1", "B2"):
                self._add_course_library("wh-" + level, level + " · Wordhoard")
            with path.open(encoding="utf8", newline="") as source:
                rows = csv.DictReader(source)
                self._db.executemany("""
                    INSERT INTO cards(library_id,id,category,english,german,prompt,answer)
                    VALUES ('wh-' || :level,:id,:category,:english,:german,:prompt,:answer)
                """, rows)
            self._db.execute("INSERT INTO app_settings VALUES ('wordhoard_v1','1')")

    @property
    def active_library(self):
        return self._active

    def libraries(self):
        return [tuple(row) for row in self._db.execute("SELECT id,name FROM libraries ORDER BY rowid")]

    def create_library(self, name, seed=False):
        name = name.strip()
        if not name:
            raise ValueError("请填写词库名称")
        library_id = uuid.uuid4().hex
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            if self._db.execute("SELECT 1 FROM libraries WHERE name=?", (name,)).fetchone():
                raise ValueError("已有同名词库")
            self._db.execute("INSERT INTO libraries VALUES (?, ?)", (library_id, name))
            if seed:
                self._seed_library(library_id)
            self._db.execute("UPDATE last_library SET library_id=?", (library_id,))
        self._active = library_id
        return library_id

    def switch_library(self, library_id):
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            if not self._db.execute("SELECT 1 FROM libraries WHERE id=?", (library_id,)).fetchone():
                raise ValueError("找不到要打开的词库")
            self._db.execute("UPDATE last_library SET library_id=?", (library_id,))
        self._active = library_id

    def delete_library(self, library_id):
        if library_id == "default":
            raise ValueError("默认词库需要保留")
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute("UPDATE last_library SET library_id='default' WHERE library_id=?", (library_id,))
            self._db.execute("DELETE FROM attempts WHERE library_id=?", (library_id,))
            self._db.execute("DELETE FROM preferences WHERE library_id=?", (library_id,))
            self._db.execute("DELETE FROM cards WHERE library_id=?", (library_id,))
            self._db.execute("DELETE FROM libraries WHERE id=?", (library_id,))
        if self._active == library_id:
            self._active = "default"

    def get_preference(self, key, default=""):
        row = self._db.execute("SELECT value FROM preferences WHERE library_id=? AND key=?",
                               (self._active, key)).fetchone()
        return default if row is None else row[0]

    def set_preference(self, key, value):
        with self._db:
            self._db.execute("""INSERT INTO preferences (library_id, key, value) VALUES (?, ?, ?)
                ON CONFLICT(library_id,key) DO UPDATE SET value=excluded.value""",
                (self._active, key, value))

    def get_theme(self):
        row = self._db.execute("SELECT value FROM app_settings WHERE key='theme'").fetchone()
        return "dark" if row and row[0] == "dark" else "light"

    def set_theme(self, mode):
        if mode not in ("light", "dark"):
            raise ValueError("不支持的主题")
        with self._db:
            self._db.execute("""INSERT INTO app_settings (key, value) VALUES ('theme', ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value""", (mode,))

    def close(self):
        self._db.close()

    def cards(self, *, bilingual_only=False):
        where = "AND english <> ''" if bilingual_only else ""
        return [dict(row) for row in self._db.execute(f"""
            SELECT id, category, english, german, prompt, answer FROM cards
            WHERE library_id=? {where} ORDER BY card_pk""", (self._active,))]

    def has_noun_forms(self):
        return bool(self._db.execute("SELECT 1 FROM cards WHERE library_id=? AND english='' LIMIT 1",
                                     (self._active,)).fetchone())

    def noun_form_sample(self, suffix):
        rows = self._db.execute("""
            SELECT id, category, english, german, prompt, answer FROM cards WHERE card_pk IN (
                SELECT card_pk FROM cards WHERE library_id=? AND english='' AND id LIKE ?
                ORDER BY random() LIMIT 100)
        """, (self._active, "%" + suffix))
        return [dict(row) for row in rows]

    def card_page(self, category, term, offset, limit):
        filters = ["library_id=?"]
        args = [self._active]
        if category:
            filters.append("category=?")
            args.append(category)
        if term:
            filters.append("instr(casefold(english || ' ' || german || ' ' || prompt || ' ' || answer), ?) > 0")
            args.append(term.casefold())
        where = " AND ".join(filters)
        count = self._db.execute(f"SELECT count(*) FROM cards WHERE {where}", args).fetchone()[0]
        offset = min(offset, max(0, (count - 1) // limit * limit))
        rows = self._db.execute(f"""SELECT id, category, english, german, prompt, answer FROM cards
                WHERE {where} ORDER BY card_pk LIMIT ? OFFSET ?""", (*args, limit, offset))
        return count, offset, [dict(row) for row in rows]

    def save_card(self, values):
        card = _normalize(values)
        if not card["id"]:
            card["id"] = uuid.uuid4().hex
        with self._db:
            self._db.execute(WRITE_CARD, {**card, "library_id": self._active})
        return card["id"]

    def delete_card(self, card_id):
        with self._db:
            self._db.execute("DELETE FROM cards WHERE library_id=? AND id=?", (self._active, card_id))

    def record(self, card_id, direction, response, correct):
        if direction not in DIRECTIONS:
            raise ValueError("无法识别此练习方向")
        if correct not in (True, False):
            raise ValueError("correct 必须是布尔值")
        with self._db:
            result = self._db.execute("""
                INSERT INTO attempts (library_id, card_pk, direction, response, correct, local_day)
                SELECT library_id, card_pk, ?, ?, ?, ? FROM cards WHERE library_id=? AND id=?
            """, (direction, response, int(correct), date.today().isoformat(), self._active, card_id))
            if result.rowcount != 1:
                raise ValueError("词条已被删除")

    def stats(self, day=None):
        today, correct = self._db.execute("""
            SELECT COUNT(*), COALESCE(SUM(correct), 0) FROM attempts WHERE library_id=? AND local_day=?
        """, (self._active, (day or date.today()).isoformat())).fetchone()
        return {"today": today, "correct": correct, "pending": len(self.mistakes())}

    def mistakes(self):
        rows = self._db.execute("""
            WITH pairs AS (
                SELECT card_pk, direction, MAX(attempt_id) AS latest, SUM(1-correct) AS errors
                FROM attempts WHERE library_id=? AND card_pk IS NOT NULL GROUP BY card_pk, direction
            )
            SELECT cards.id, cards.category, cards.english, cards.german, cards.prompt, cards.answer,
                   pairs.direction, attempts.response, pairs.errors
            FROM pairs JOIN attempts ON attempts.attempt_id = pairs.latest
            JOIN cards ON cards.card_pk = pairs.card_pk
            WHERE attempts.correct = 0 ORDER BY pairs.latest DESC
        """, (self._active,))
        return [dict(row) for row in rows]

    def preview_csv(self, path):
        """Read UTF-8 CSV and validate every row without modifying the vocabulary."""
        try:
            with open(path, encoding="utf-8-sig", newline="") as source:
                reader = csv.reader(source, strict=True)
                header = [name.strip() for name in next(reader, [])]
                native_anki = set(header) == anki_csv.COLUMNS
                if not native_anki and not set(REQUIRED).issubset(header):
                    raise ValueError("普通 CSV 表头必须包含 category、english 和 german；Anki 搭配 CSV 请保留原始表头")
                if len(set(header)) != len(header) or (not native_anki and set(header) - set(FIELDS)):
                    raise ValueError("CSV 表头含重复或未知列名")
                rows = []
                for values in reader:
                    if not values or (len(values) == 1 and not values[0].strip()):
                        continue
                    if len(values) != len(header):
                        raise ValueError(f"CSV 第 {reader.line_num} 行的字段数量与表头不同")
                    row = dict(zip(header, values))
                    if native_anki:
                        try:
                            row = anki_csv.adapt_row(row)
                        except ValueError as exc:
                            raise ValueError(f"第 {reader.line_num} 行：{exc}") from exc
                    rows.append((reader.line_num, row))
        except UnicodeDecodeError as exc:
            raise ValueError("CSV 文件需要使用 UTF-8 编码") from exc
        except csv.Error as exc:
            raise ValueError(f"CSV 第 {reader.line_num} 行格式有误：{exc}") from exc
        return self._import_plan(rows)

    def _import_plan(self, numbered_rows):
        saved = {card["id"]: card for card in self.cards()}
        ids_by_identity = defaultdict(list)
        for card in saved.values():
            ids_by_identity[_identity(card)].append(card["id"])

        seen = set()
        plan = {"library_id": self._active, "rows": [], "inserts": 0, "updates": 0, "unchanged": 0}
        for line, values in numbered_rows:
            try:
                card = _normalize(values)
                if not card["id"]:
                    identity = _identity(card)
                    matches = ids_by_identity[identity]
                    if len(matches) > 1:
                        raise ValueError("多个已有词条与本行匹配，请提供 id")
                    if matches:
                        card["id"] = matches[0]
                    else:
                        key = json.dumps(identity, ensure_ascii=False)
                        card["id"] = "csv-" + uuid.uuid5(uuid.NAMESPACE_URL, key).hex
                if card["id"] in seen:
                    raise ValueError("同一文件多次指定同一词条，请检查 id 或提示语")
            except ValueError as exc:
                raise ValueError(f"第 {line} 行：{exc}") from exc

            seen.add(card["id"])
            current = saved.get(card["id"])
            if current is None:
                plan["inserts"] += 1
            elif current == card:
                plan["unchanged"] += 1
            else:
                plan["updates"] += 1
            plan["rows"].append(card)
        return plan

    def apply_import(self, preview):
        """Commit the preview in one transaction; recalculate counts under the lock."""
        if preview.get("library_id", self._active) != self._active:
            raise ValueError("当前词库已切换，请在目标词库中重新预览导入")
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            plan = self._import_plan(enumerate(preview["rows"], start=2))
            self._db.executemany(WRITE_CARD, ({**card, "library_id": self._active} for card in plan["rows"]))
        return {key: plan[key] for key in ("inserts", "updates", "unchanged")}
