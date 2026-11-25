"""Question selection, local grading, and the practice screen."""
import random
import sqlite3
import time
import tkinter as tk
import unicodedata
from tkinter import ttk

import ui_common as ui
from learning_data import TENSES, VERB_FEATURES
from ui_common import CATEGORIES, DIRECTIONS, button, label, panel, select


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


class Practice:
    def __init__(self, app, frame, review=None):
        self.app = app
        self.frame = frame
        self.review = review
        self.cards = app.store.cards(bilingual_only=True)
        self.has_forms = app.store.has_noun_forms()
        directions = [DIRECTIONS[key] for key in ("en-de", "de-en")] if self.cards or not self.has_forms else []
        if self.has_forms:
            directions.append(DIRECTIONS["de-form"])
        self.deck = []
        self.current = None
        self.graded = False
        self.return_down = False
        self.last_click = None
        self.input_widgets = []
        self.previous_result = ""
        self.filter_widgets = {}
        self.filter_labels = {}
        self.filter_values = {}
        toolbar = panel(frame)
        toolbar.pack(fill="x", pady=(0, 6))
        for column, (key, caption, options) in enumerate((
            ("category", "题目类型", ("全部类型", *CATEGORIES.values())),
            ("direction", "练习方向", directions),
            ("tense", "动词时态", ("全部时态", *TENSES)),
            ("person", "动词人称", ("全部人称", "ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie")),
            ("noun_mode", "名词专项", ("全部题型", "正常题型", "只填冠词", "只填复数")),
        )):
            saved = app.store.get_preference("practice." + key, options[0])
            value = tk.StringVar(value=saved if saved in options else options[0])
            self.filter_values[key] = value
            toolbar.columnconfigure(column, weight=1, uniform="filter")
            caption_label = label(toolbar, caption, 9, ui.MUTED)
            caption_label.grid(row=0, column=column, sticky="w")
            self.filter_labels[key] = caption_label
            widget = select(toolbar, value, options, self.reset, 8)
            widget.grid(row=1, column=column, padx=(0, 5), sticky="ew")
            self.filter_widgets[key] = widget
        self.kind, self.direction, self.tense, self.person, self.noun_mode = self.filter_values.values()
        self.hint = label(frame, "", 9, ui.MUTED)
        self.box = panel(frame, ui.WHITE, highlightbackground=ui.LINE, highlightthickness=1, padx=16, pady=9)
        self.box.pack(fill="both", expand=True)
        if review is None:
            self.reset(save=False)
        else:
            self.deck = list(reversed(review))
            self.total = len(self.deck)
            for widget in self.filter_widgets.values():
                widget.configure(state="disabled")
            self._set_hint("错题重练沿用原题的方向与条件。")
            self.next()

    def _set_hint(self, text):
        self.hint.configure(text=text)
        if text:
            self.hint.pack(fill="x", pady=(0, 6), before=self.box)
        else:
            self.hint.pack_forget()

    def _show_filters(self, keys, start, visible, editable=False):
        for column, key in enumerate(keys, start=start):
            combo = self.filter_widgets[key]
            combo.configure(state="readonly" if editable else "disabled")
            for widget in (self.filter_labels[key], combo):
                if visible:
                    widget.grid()
                else:
                    widget.grid_remove()
            combo.master.columnconfigure(column, weight=int(visible), uniform="filter" if visible else "")

    def reset(self, save=True):
        form_mode = self.direction.get() == DIRECTIONS["de-form"]
        self.filter_widgets["category"].configure(state="disabled" if form_mode else "readonly")
        if form_mode:
            self.kind.set(CATEGORIES["noun"])
        modes = ["全部题型", "只填冠词", "只填复数"]
        if not form_mode:
            modes.insert(1, "正常题型")
        self.filter_widgets["noun_mode"].configure(values=modes)
        if self.noun_mode.get() not in modes:
            self.noun_mode.set("全部题型")
        is_verb = self.kind.get() == CATEGORIES["verb"]
        verb_mode = is_verb and self.direction.get() == DIRECTIONS["en-de"]
        self._show_filters(("tense", "person"), 2, is_verb, verb_mode)
        noun_special = self.kind.get() == CATEGORIES["noun"] and self.direction.get() != DIRECTIONS["de-en"]
        self._show_filters(("noun_mode",), 4, noun_special, noun_special)
        hint = "德译英练习考查词义。切换到英译德可按时态和人称练习变位。" if is_verb and not verb_mode else ""
        if form_mode:
            hint = "每轮随机抽取最多 100 题。同一词头有多种收录答案时，填写其中一种即可。"
        if save:
            try:
                for key, variable in self.filter_values.items():
                    self.app.store.set_preference("practice." + key, variable.get())
            except sqlite3.Error as exc:
                hint = f"当前筛选仍然有效，设置未能保存：{exc}"
        self._set_hint(hint)
        self.previous_result = ""
        direction = next(k for k, name in DIRECTIONS.items() if name == self.direction.get())
        groups = {}
        seen = set()
        suffix = {"只填冠词": ".article", "只填复数": ".bareplural"}.get(self.noun_mode.get(), "")
        cards = self.app.store.noun_form_sample(suffix) if form_mode else self.cards
        for card in cards:
            if self.kind.get() not in ("全部类型", CATEGORIES[card["category"]]):
                continue
            if noun_special and self.noun_mode.get() not in ("全部题型", noun_mode(card)):
                continue
            if verb_mode:
                tense, person = VERB_FEATURES.get(card["id"], ("", ""))
                if self.tense.get() not in ("全部时态", tense) or self.person.get() not in ("全部人称", person):
                    continue
            if direction == "de-en":
                key = (card["german"], card["english"])
                if key in seen:
                    continue
                seen.add(key)
            groups.setdefault(card["category"], []).append({**card, "direction": direction})
        for bucket in groups.values():
            random.shuffle(bucket)
        self.deck = []
        while groups:
            keys = list(groups)
            random.shuffle(keys)
            for key in keys:
                self.deck.append(groups[key].pop())
                if not groups[key]:
                    del groups[key]
        self.deck.reverse()
        self.total = len(self.deck)
        self.next()

    def next(self):
        for child in self.box.winfo_children():
            child.destroy()
        self.current = None
        self.graded = False
        self.input_widgets = []
        self.box.unbind("<Configure>")
        if not self.deck:
            if self.review is not None:
                self._show_filters(("tense", "person"), 2, False)
                self._show_filters(("noun_mode",), 4, False)
            if self.total or self.review is not None:
                msg = "这一轮练完了"
            elif not self.cards and not self.has_forms:
                msg = "这个词库还是空的"
            else:
                msg = "当前条件下没有题目，请调整上方筛选。"
            label(self.box, msg, 14, bold=True).pack(anchor="w", pady=(12, 15))
            self.result = label(self.box, self.previous_result, 10, ui.TEAL)
            self.result.pack(fill="x")
            if self.review is not None:
                button(self.box, "返回错题集", self.app.show_mistakes, True).pack(anchor="w", pady=9)
            elif not self.cards and not self.has_forms:
                button(self.box, "添加或导入词条", self.app.show_library, True).pack(anchor="w", pady=9)
            elif self.total:
                button(self.box, "再练一轮", self.reset, True).pack(anchor="w", pady=9)
            return
        self.current = card = self.deck.pop()
        direction = card["direction"]
        if self.review is not None:
            self.kind.set(CATEGORIES[card["category"]])
            self.direction.set(DIRECTIONS[direction])
            tense, person = VERB_FEATURES.get(card["id"], ("全部时态", "全部人称"))
            self.tense.set(tense)
            self.person.set(person)
            self._show_filters(("tense", "person"), 2, card["category"] == "verb")
            self.noun_mode.set(noun_mode(card))
            self._show_filters(("noun_mode",), 4, card["category"] == "noun" and direction != "de-en")
        header = panel(self.box, ui.WHITE)
        header.pack(fill="x")
        label(header, f"{CATEGORIES[card['category']]}  ·  {DIRECTIONS[direction]}", 9, ui.TEAL, True).pack(side="left")
        label(header, f"{self.total - len(self.deck)} / {self.total}", 9, ui.MUTED).pack(side="right")
        self.result = label(self.box, "", 10, ui.TEAL, wraplength=590)
        content = panel(self.box, ui.WHITE)
        content.pack(fill="x", pady=(ui.px(self.box, 18), 0))
        self.result.pack(fill="x", pady=(8, 1))
        cue = card["english"] if direction == "en-de" else card["german"]
        if direction == "en-de" and noun_mode(card) in ("只填冠词", "只填复数"):
            article, space, lemma = card["german"].partition(" ")
            cue = lemma if space and article in ("der", "die", "das") else card["german"]
        question = label(content, cue, 21 if len(cue) < 45 else 16, bold=True, wraplength=610)
        question.pack(fill="x", pady=(3, 1))
        choices = self.choices(card) if direction == "de-en" else []
        prompt = (card["prompt"] or "写出对应的德语。") if direction != "de-en" else (
            "点选对应的英语释义。" if choices else "写出对应的英语释义。")
        instruction = label(content, prompt, 11, color=ui.MUTED, wraplength=620)
        instruction.pack(fill="x", pady=(0, 6))
        self.answer = tk.StringVar()
        self.accepted = german_answers(card) if direction != "de-en" else [card["english"]]
        if choices:
            for choice in choices:
                widget = tk.Button(content, text=choice, anchor="w", justify="left", relief="flat",
                                   bg=ui.MINT, activebackground=ui.TEAL, activeforeground=ui.WHITE, fg=ui.INK,
                                   highlightbackground=ui.LINE, highlightcolor=ui.TEAL, disabledforeground=ui.MUTED,
                                   highlightthickness=1, borderwidth=0,
                                   font=(ui.FONT, 10), wraplength=590, padx=12, pady=2, cursor="hand2", takefocus=True,
                                   command=lambda value=choice: self.choose(card, value))
                widget.pack(fill="x", pady=1)
                widget.bind("<ButtonPress-1>", self.guard_click)
                self.input_widgets.append(widget)
        else:
            entry = ttk.Entry(content, textvariable=self.answer, font=(ui.FONT, 13))
            entry.pack(fill="x", pady=(0, 2))
            self.input_widgets.append(entry)
        for widget in self.input_widgets:
            widget.bind("<Return>", self.handle_return)
            widget.bind("<KP_Enter>", self.handle_return)
        # Leave choices neutral until the learner clicks or tabs to one.
        focus_target = content if choices else self.input_widgets[0]
        focus_target.focus_set()
        feedback = self.previous_result or ("选择即提交" if choices else "输入后按 Enter 提交")
        self.result.configure(text=feedback, fg=ui.TEAL if self.previous_result else ui.MUTED)
        wraps = [question, instruction, self.result] + (self.input_widgets if choices else [])
        self.box.bind("<Configure>", lambda e: self._wrap(e, wraps))

    def _wrap(self, event, widgets):
        for widget in widgets:
            widget.configure(wraplength=max(120, event.width - 62))

    def choices(self, card):
        # A headword may have several legitimate English senses.
        senses = {c["english"] for c in self.cards if c["german"] == card["german"]}
        pool = {c["english"] for c in self.cards if c["category"] == card["category"]} - senses
        if not pool:
            return []
        options = [card["english"], *random.sample(sorted(pool), min(2, len(pool)))]
        random.shuffle(options)
        return options

    def guard_click(self, event):
        # A double-click can land on a different question at the same screen position.
        now = time.monotonic()
        previous = self.last_click
        self.last_click = (now, event.x_root, event.y_root)
        if previous and now - previous[0] < 0.45 and abs(event.x_root - previous[1]) < 5 and abs(event.y_root - previous[2]) < 5:
            return "break"

    def choose(self, card, value):
        if self.current is card and not self.graded and self.box.winfo_exists():
            self.answer.set(value)
            self.submit()

    def handle_return(self, event):
        if not self.current or event.widget not in [*self.input_widgets, self.result]:
            return
        if self.return_down:
            return "break"
        self.return_down = True
        if self.graded:
            self.next()
        elif isinstance(event.widget, tk.Button):
            event.widget.invoke()
        else:
            self.submit()
        return "break"

    def release_return(self, _event):
        self.return_down = False

    def submit(self):
        if self.current is None or self.graded or not self.box.winfo_exists():
            return
        answer = self.answer.get().strip()
        if not answer:
            self.result.configure(text="先写下答案，再按 Enter。", fg=ui.RUST)
            return
        card = self.current
        ok = grade(answer, self.accepted, card["direction"])
        try:
            self.app.store.record(card["id"], card["direction"], answer, ok)
        except ValueError as exc:
            self.graded = True
            self.result.configure(text=f"{exc}。按 Enter 跳过此题。", fg=ui.RUST)
            self.result.focus_set()
            return
        except sqlite3.Error as exc:
            self.result.configure(text=f"本次答题未保存：{exc}。请重试。", fg=ui.RUST)
            return
        self.graded = True
        display = " / ".join(self.accepted)
        self.app.update_stats()
        if ok:
            self.previous_result = f"上一题答对了　{display}"
            self.next()
        else:
            self.previous_result = ""
            for widget in self.input_widgets:
                widget.configure(state="disabled")
            self.result.configure(text=f"已加入错题集　·　参考答案：{display}　·　按 Enter 继续", fg=ui.RUST)
            self.result.focus_set()
