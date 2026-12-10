"""Start the offline English–German trainer."""
import csv
import os
import sqlite3
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from learning_data import study_cards
from display_support import enable_high_dpi, px
from library_ui import Library, Reference
from anki_csv import adapt_row
from noun_data import full_noun_cards, noun_cards
from practice import Practice, german_answers
from storage import FIELDS, Store
import ui_common as ui
from ui_common import CATEGORIES, DIRECTIONS, FONT, button, label, panel, select, table


class TrainerApp:
    def __init__(self, root, store, pdf_root=None):
        self.root, self.store = root, store
        self.pdf_root = Path(pdf_root) if pdf_root is not None else (store.path or database_path()).parent / "reference_pdfs"
        root.title("词间 · 英德学习手册")
        ui.style_widgets(root)
        self.theme = store.get_theme()
        ui.set_theme(root, self.theme)
        root.configure(bg=ui.PAPER)
        usable_width = root.winfo_screenwidth() - px(root, 20)
        usable_height = root.winfo_screenheight() - px(root, 80)
        root.geometry(f"{min(px(root, 1030), usable_width)}x{min(px(root, 720), usable_height)}")
        root.minsize(min(px(root, 775), usable_width), min(px(root, 560), usable_height))
        self.nav = {}
        self.indicators = {}
        self.practice = None
        self.routes = {"练习": self.show_practice, "错题集": self.show_mistakes,
                       "词库管理": self.show_library, "速查表": self.show_reference}
        self.build_sidebar()
        self.main = panel(root, ui.PAPER, padx=21, pady=16)
        self.main.pack(side="left", fill="both", expand=True)
        heading = panel(self.main)
        heading.pack(fill="x", pady=(0, px(root, 12)))
        self.title = label(heading, "", 19, bold=True)
        self.title.pack(side="left")
        button(heading, "新建词库", self.new_library_dialog).pack(side="right")
        self.library_name = tk.StringVar()
        self.library_select = select(heading, self.library_name, (), self.switch_library, 17)
        self.library_select.pack(side="right", padx=px(root, 8))
        label(heading, "当前词库", 9, ui.MUTED).pack(side="right")
        self.refresh_libraries()
        self.metrics = panel(self.main, ui.WHITE, padx=7, pady=6, highlightthickness=1, highlightbackground=ui.LINE)
        self.metric_values = []
        for col, name in enumerate(("今日答题", "今日正确率", "待复习错题")):
            self.metrics.columnconfigure(col, weight=1, uniform="metric")
            tile = panel(self.metrics, ui.WHITE, padx=10)
            tile.grid(row=0, column=col, sticky="ew")
            if col:
                panel(tile, ui.LINE, width=1, height=32).pack(side="left", padx=(0, px(root, 12)))
            label(tile, name, 9, ui.MUTED).pack(anchor="w")
            value = label(tile, "—", 14, ui.TEAL, True)
            value.pack(anchor="w")
            self.metric_values.append(value)
        self.body = panel(self.main)
        self.body.pack(fill="both", expand=True)
        for key in ("Return", "KP_Enter"):
            root.bind(f"<KeyPress-{key}>", self.enter)
            root.bind(f"<KeyRelease-{key}>", self.release_enter)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.show_practice()
        self.timer = root.after(60000, self.tick)

    def build_sidebar(self):
        root = self.root
        self.sidebar = panel(root, ui.DARK, width=205, padx=14, pady=16)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        brand = panel(self.sidebar, padx=8)
        brand.pack(fill="x", pady=(px(root, 8), px(root, 26)))
        mark = tk.Canvas(brand, width=px(root, 30), height=px(root, 28),
                         bg=ui.DARK, highlightthickness=0)
        mark.pack(side="left")
        for points, color in (((2, 4, 14, 7, 14, 25, 2, 21), ui.BRAND),
                              ((17, 7, 29, 3, 29, 21, 17, 25), ui.BRAND_LIGHT)):
            mark.create_polygon(*[px(root, n) for n in points], fill=color)
        label(brand, "词间", 17, ui.NAV_TEXT, True).pack(side="left", padx=px(root, 8))
        for name, command in self.routes.items():
            row = panel(self.sidebar)
            row.pack(fill="x", pady=px(root, 2))
            indicator = panel(row, ui.DARK, width=3)
            indicator.pack(side="left", fill="y")
            self.indicators[name] = indicator
            nav = tk.Button(row, text=name, command=command, anchor="w", relief="flat", overrelief="flat",
                            font=(FONT, 11), padx=px(root, 16), pady=px(root, 9), borderwidth=0,
                            bg=ui.DARK, fg=ui.NAV_MUTED, activebackground=ui.NAV_HOVER, activeforeground=ui.NAV_TEXT,
                            highlightthickness=0, cursor="hand2", takefocus=True)
            nav.pack(fill="x", expand=True)
            self.nav[name] = nav
        appearance = panel(self.sidebar, padx=4)
        appearance.pack(side="bottom", fill="x")
        label(appearance, "外观", 9, ui.NAV_MUTED).pack(anchor="w", pady=(0, px(root, 6)))
        switch = panel(appearance)
        switch.pack(fill="x")
        self.theme_buttons = {}
        for column, (mode, title) in enumerate((("light", "浅色"), ("dark", "深色"))):
            switch.columnconfigure(column, weight=1, uniform="themes")
            btn = tk.Button(switch, text=title, command=lambda m=mode: self.change_theme(m),
                            font=(FONT, 10), relief="flat", overrelief="flat", borderwidth=0,
                            activebackground=ui.NAV_HOVER, activeforeground=ui.NAV_TEXT,
                            cursor="hand2", pady=px(root, 4), highlightthickness=0)
            btn.grid(row=0, column=column, sticky="ew")
            self.theme_buttons[mode] = btn
        self.update_theme_buttons()

    def update_theme_buttons(self):
        for mode, btn in self.theme_buttons.items():
            active = mode == self.theme
            btn.configure(bg=ui.NAV_HOVER if active else ui.DARK,
                          fg=ui.NAV_TEXT if active else ui.NAV_MUTED,
                          font=(FONT, 10, "bold" if active else "normal"))

    def change_theme(self, mode):
        if self.theme == mode:
            return
        try:
            self.store.set_theme(mode)
        except sqlite3.Error as exc:
            messagebox.showerror("无法保存外观设置", str(exc), parent=self.root)
            return
        ui.set_theme(self.root, mode)
        self.theme = mode
        self.update_theme_buttons()

    def page(self, name, heading, metrics=False):
        self.practice = None
        self.active_page = name
        for child in self.body.winfo_children():
            child.destroy()
        for key, nav in self.nav.items():
            nav.configure(fg=ui.NAV_TEXT if key == name else ui.NAV_MUTED,
                          bg=ui.NAV_HOVER if key == name else ui.DARK,
                          font=(FONT, 11, "bold" if key == name else "normal"))
            self.indicators[key].configure(bg=ui.NAV_ACTIVE if key == name else ui.DARK)
        self.title.configure(text=heading)
        if metrics:
            self.metrics.pack(fill="x", pady=(0, 12), before=self.body)
        else:
            self.metrics.pack_forget()
        self.update_stats()

    def update_stats(self):
        counts = self.store.stats()
        today, correct = counts["today"], counts["correct"]
        values = [str(today), (f"{correct / today:.0%}  ·  {correct}/{today}" if today else "—"),
                  str(counts["pending"])]
        for label_widget, value in zip(self.metric_values, values):
            label_widget.configure(text=value)

    def tick(self):
        if not self.root.tk.call("grab", "current", self.root):
            self.refresh_libraries()
        self.update_stats()
        self.timer = self.root.after(60000, self.tick)

    def enter(self, event):
        if self.practice and event.widget.winfo_toplevel() == self.root:
            return self.practice.handle_return(event)

    def release_enter(self, event):
        if self.practice:
            self.practice.release_return(event)

    def refresh_libraries(self):
        self.library_ids = {name: key for key, name in self.store.libraries()}
        stale = self.store.active_library not in self.library_ids.values()
        if stale:
            self.store.switch_library("default")
        self.library_select.configure(values=tuple(self.library_ids))
        self.library_name.set(next(name for name, key in self.library_ids.items()
                                   if key == self.store.active_library))
        if stale and hasattr(self, "active_page"):
            self.routes[self.active_page]()

    def switch_library(self):
        key = self.library_ids.get(self.library_name.get())
        if key is None or key == self.store.active_library:
            return
        try:
            self.store.switch_library(key)
        except (ValueError, sqlite3.Error) as exc:
            self.refresh_libraries()
            messagebox.showerror("切换失败", str(exc), parent=self.root)
            return
        self.routes[self.active_page]()

    def new_library_dialog(self):
        dialog = tk.Toplevel(self.root, bg=ui.PAPER)
        dialog.title("新建词库")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        form = panel(dialog, padx=22, pady=18)
        form.pack(fill="both", expand=True)
        label(form, "词库名称", bold=True).pack(anchor="w", pady=(0, 6))
        name = tk.StringVar()
        entry = ttk.Entry(form, textvariable=name, width=34)
        entry.pack(fill="x")
        label(form, "初始内容", bold=True).pack(anchor="w", pady=(15, 4))
        seed = tk.BooleanVar(value=False)
        for text, value in (("空词库，可自行添加或导入 CSV", False), ("使用内置基础题库", True)):
            ttk.Radiobutton(form, text=text, variable=seed, value=value).pack(anchor="w", pady=3)
        status = label(form, "", color=ui.RUST)
        status.pack(fill="x")

        def save(_event=None):
            try:
                self.store.create_library(name.get().strip(), seed=seed.get())
            except (ValueError, sqlite3.Error) as exc:
                status.configure(text=str(exc))
                return "break"
            dialog.destroy()
            self.refresh_libraries()
            self.show_library()
            return "break"

        actions = panel(form)
        actions.pack(fill="x", pady=(4, 0))
        button(actions, "创建并切换", save, True).pack(side="right")
        button(actions, "取消", dialog.destroy).pack(side="right", padx=7)
        entry.bind("<Return>", save)
        dialog.bind("<Escape>", lambda _e: dialog.destroy())
        dialog.update_idletasks()
        x = max(0, self.root.winfo_rootx() + (self.root.winfo_width() - dialog.winfo_reqwidth()) // 2)
        y = max(0, self.root.winfo_rooty() + (self.root.winfo_height() - dialog.winfo_reqheight()) // 2)
        dialog.geometry(f"+{x}+{y}")
        dialog.grab_set()
        entry.focus_set()

    def show_practice(self, review=None):
        self.page("练习" if review is None else "错题集", "词汇练习" if review is None else "错题重练", True)
        self.practice = Practice(self, self.body, review)

    def show_library(self):
        self.page("词库管理", "词库管理")
        if self.store.active_library != "default":
            button(self.body, "删除当前词库", self.delete_current_library).pack(
                side="bottom", anchor="e", pady=(8, 0))
        self.library = Library(self.body, self.store)

    def delete_current_library(self):
        library_id = self.store.active_library
        if library_id == "default":
            return
        name = self.library_name.get()
        if not messagebox.askyesno("删除词库",
                f"永久删除「{name}」及其中的词条、答题记录和错题？此操作无法撤销。",
                default="no", parent=self.root):
            return
        try:
            self.store.delete_library(library_id)
        except sqlite3.Error as exc:
            messagebox.showerror("删除失败", str(exc), parent=self.root)
            return
        self.refresh_libraries()
        self.show_library()

    def show_reference(self):
        self.page("速查表", "速查表")
        self.reference = Reference(self.body, self.pdf_root)

    def show_mistakes(self):
        self.page("错题集", "错题集", True)
        rows = self.store.mistakes()
        if not rows:
            box = panel(self.body, ui.WHITE, padx=24, pady=22, highlightbackground=ui.LINE, highlightthickness=1)
            box.pack(fill="both", expand=True)
            label(box, "暂无待复习的错题", 15, bold=True).pack(anchor="w")
            label(box, "答错的题会出现在这里。同一道题按相同方向答对后，会自动移出。", color=ui.MUTED,
                  wraplength=560).pack(anchor="w", pady=(6, 15))
            button(box, "开始练习", self.show_practice, True).pack(anchor="w")
            return
        toolbar = panel(self.body)
        toolbar.pack(fill="x", pady=(0, 10))
        button(toolbar, "重练全部", lambda: self.show_practice(rows), True).pack(side="left")

        def selected():
            selection = tree.selection()
            if selection:
                self.show_practice([rows[int(selection[0])]])
        button(toolbar, "重练选中题", selected).pack(side="left", padx=8)
        tree = table(self.body, ("类型", "练习方向", "词条", "上次作答", "累计答错"), (76, 110, 155, 170, 70))
        for i, row in enumerate(rows):
            tree.insert("", "end", iid=str(i), values=(CATEGORIES[row["category"]], DIRECTIONS[row["direction"]],
                        row["german"], row["response"], row["errors"]))
        detail = label(self.body, "", color=ui.INK, wraplength=640, pady=8)
        detail.pack(fill="x")

        def describe(_event=None):
            selection = tree.selection()
            if selection:
                row = rows[int(selection[0])]
                if row["direction"] != "de-en":
                    detail.configure(text=f"{row['english']}　{row['prompt']}　参考答案：{' / '.join(german_answers(row))}")
                else:
                    detail.configure(text=f"{row['german']}　参考释义：{row['english']}")
        tree.bind("<<TreeviewSelect>>", describe)
        tree.bind("<Double-1>", lambda _event: selected())
        tree.selection_set("0")
        describe()

    def close(self):
        self.root.after_cancel(self.timer)
        self.store.close()
        self.root.destroy()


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
        store.install_wordhoard(Path(__file__).resolve().parent / "data" / "wordhoard-cards.csv")
    except Exception:
        store.close()
        raise
    return store


def main():
    enable_high_dpi()
    root = tk.Tk()
    try:
        store = open_store(database_path())
        TrainerApp(root, store)
    except Exception as exc:
        root.withdraw()
        messagebox.showerror("启动失败", f"无法打开英德学习手册。\n{exc}", parent=root)
        root.destroy()
        raise
    root.mainloop()


if __name__ == "__main__":
    main()
