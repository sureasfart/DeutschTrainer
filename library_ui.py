"""Vocabulary management and reference tables with personal PDF materials."""
from collections import Counter
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

from learning_data import REFERENCE
from reference_pdf import ReferencePDFs
from storage import NOUN_FORMS_LIBRARY
import ui_common as ui
from ui_common import CATEGORIES, button, label, panel, search_row, select, table


class Library:
    def __init__(self, frame, store):
        self.frame = frame
        self.store = store
        self.offset = 0
        self.page_size = 200
        self.query, bar = search_row(frame, "搜索词条", self.refresh)
        self.category = tk.StringVar(value="全部类型")
        select(bar, self.category, ["全部类型", *CATEGORIES.values()], self.refresh, 10).pack(side="left", padx=(10, 0))
        toolbar = panel(frame)
        toolbar.pack(fill="x", pady=(0, 12))
        for text, command in (("新增词条", lambda: self.edit(True)), ("编辑", self.edit),
                              ("删除", self.remove), ("导入 CSV", self.import_csv)):
            button(toolbar, text, command, text == "新增词条").pack(side="left", padx=(0, 7))
        self.count = label(toolbar, "", color=ui.MUTED)
        self.count.pack(side="right")
        paging = panel(frame)
        paging.pack(side="bottom", fill="x")
        self.forward = button(paging, "下一页", lambda: self.turn_page(1))
        self.forward.pack(side="right")
        self.back = button(paging, "上一页", lambda: self.turn_page(-1))
        self.back.pack(side="right", padx=5)
        self.noun_library = store.active_library == NOUN_FORMS_LIBRARY
        headings = ("类型", "英语释义", "德语词条", "题目要求")
        widths = (74, 140, 160, 290)
        if self.noun_library:
            headings += ("参考答案",)
            widths += (125,)
        self.tree = table(frame, headings, widths, fit_page_contents=True)
        self.tree.bind("<Double-1>", lambda _: self.edit())
        self.tree.bind("<Return>", lambda _: self.edit())
        self.refresh()

    def refresh(self):
        self.offset = 0
        self.render_page()

    def turn_page(self, step):
        self.offset = max(0, self.offset + step * self.page_size)
        self.render_page()

    def render_page(self):
        category = next((key for key, name in CATEGORIES.items() if name == self.category.get()), None)
        count, self.offset, page = self.store.card_page(category, self.query.get().strip(), self.offset, self.page_size)
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        if self.noun_library:
            visible = "#all" if any(row["english"] for row in page) else ("c0", "c2", "c3", "c4")
            self.tree.configure(displaycolumns=visible)
        for row in page:
            kind = CATEGORIES[row["category"]]
            values = [kind, row["english"], row["german"], row["prompt"]]
            if self.noun_library:
                values.append(" / ".join(row["answer"].split("|")) or row["german"])
            self.tree.insert("", "end", iid=row["id"], values=[" ".join(v.split()) for v in values])
            self.rows[row["id"]] = row
        ui.fit_table_columns(self.tree)
        self.tree.xview_moveto(0)
        self.back.state(["!disabled"] if self.offset else ["disabled"])
        end = self.offset + len(page)
        self.forward.state(["!disabled"] if end < count else ["disabled"])
        self.count.configure(text=f"{self.offset + 1}–{end} / {count}" if count else "共 0 条")

    def selected(self):
        selection = self.tree.selection()
        if selection:
            return self.rows[selection[0]]
        messagebox.showinfo("选择词条", "请先在列表中选中一个词条。", parent=self.frame)

    def edit(self, new=False):
        row = {} if new else self.selected()
        if row is None:
            return
        win = tk.Toplevel(self.frame, bg=ui.PAPER)
        win.title("新增词条" if new else "编辑词条")
        win.transient(self.frame.winfo_toplevel())
        win.resizable(True, False)
        form = panel(win, padx=22, pady=18)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        fields = (("category", "类型"), ("english", "英语释义"), ("german", "德语词条"),
                  ("prompt", "题目要求或挖空句"), ("answer", "可接受的德语答案"))
        values = {}
        for i, (key, caption) in enumerate(fields):
            label(form, caption).grid(row=i, column=0, sticky="w", pady=6, padx=(0, 12))
            value = tk.StringVar(value=row.get(key, ""))
            values[key] = value
            if key == "category":
                value.set(CATEGORIES[row.get(key, "noun")])
                widget = select(form, value, CATEGORIES.values(), lambda: None)
            else:
                widget = ttk.Entry(form, textvariable=value, width=45)
            widget.grid(row=i, column=1, sticky="ew", pady=6)
            if key == "english":
                widget.focus_set()
        label(form, "多个答案用 | 分隔。答案留空时使用德语词条。", color=ui.MUTED).grid(row=5, columnspan=2, sticky="w", pady=6)

        def save():
            data = {key: v.get().strip() for key, v in values.items()}
            data["category"] = next(k for k, name in CATEGORIES.items() if name == data["category"])
            data["id"] = row.get("id") or "user-" + uuid4().hex
            is_form = row.get("category") == "noun" and not row.get("english")
            if not data["german"] or (not data["english"] and not is_form):
                messagebox.showwarning("未填写完整", "请填写英语释义和德语词条。", parent=win)
                return
            try:
                self.store.save_card(data)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("保存失败", str(exc), parent=win)
                return
            win.destroy()
            self.refresh()
            if self.tree.exists(data["id"]):
                self.tree.selection_set(data["id"])
                self.tree.see(data["id"])
        button(form, "保存词条", save, True).grid(row=6, column=1, sticky="e", pady=(12, 0))
        win.bind("<Escape>", lambda _: win.destroy())
        win.grab_set()

    def remove(self):
        row = self.selected()
        if row and messagebox.askyesno("删除词条", f"删除「{row['german']}」这道题？已完成的答题仍计入统计。", parent=self.frame):
            try:
                self.store.delete_card(row["id"])
            except sqlite3.Error as exc:
                messagebox.showerror("删除失败", str(exc), parent=self.frame)
                return
            self.refresh()

    def import_csv(self):
        path = filedialog.askopenfilename(parent=self.frame, title="选择英德词库 CSV",
                                          filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            preview = self.store.preview_csv(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("无法导入", str(exc), parent=self.frame)
            return
        samples = "\n".join(f"{r['english']}  →  {r['german']}" for r in preview["rows"][:5])
        counts = f"新增 {preview['inserts']} 条，更新 {preview['updates']} 条，相同 {preview['unchanged']} 条。"
        if messagebox.askokcancel("预览导入结果", counts + "\n\n" + samples, parent=self.frame):
            try:
                actual = self.store.apply_import(preview)
            except (OSError, ValueError, sqlite3.Error) as exc:
                messagebox.showerror("无法导入", str(exc), parent=self.frame)
                return
            self.refresh()
            summary = f"新增 {actual['inserts']} 条，更新 {actual['updates']} 条，相同 {actual['unchanged']} 条。"
            messagebox.showinfo("导入完成", summary, parent=self.frame)


class Reference:
    def __init__(self, frame, pdf_root):
        self.frame = frame
        self.pdfs = ReferencePDFs(pdf_root)
        tabs = panel(frame)
        tabs.pack(fill="x", pady=(0, 14))
        self.active = next(iter(REFERENCE))
        self.tabs = {}
        for title in REFERENCE:
            widget = button(tabs, title, lambda title=title: self.show(title))
            widget.pack(side="left", padx=(0, 7))
            self.tabs[title] = widget
        self.query, _ = search_row(frame, "表内检索", self.refresh)
        documents = panel(frame)
        documents.pack(fill="x", pady=(0, 9))
        label(documents, "栏目 PDF", color=ui.MUTED).pack(side="left", padx=(0, 9))
        self.pdf_name = tk.StringVar()
        self.pdf_menu = select(documents, self.pdf_name, (), lambda: None, 10)
        self.pdf_menu.pack(side="left", fill="x", expand=True)
        self.open_button = button(documents, "打开 PDF", self.open_pdf)
        self.open_button.pack(side="left", padx=(7, 0))
        button(documents, "导入 PDF", self.import_pdf).pack(side="left", padx=(7, 0))
        self.remove_button = button(documents, "删除 PDF", self.remove_pdf)
        self.remove_button.pack(side="left", padx=(7, 0))
        self.body = panel(frame)
        self.body.pack(fill="both", expand=True)
        self.detail = label(frame, "", color=ui.INK, wraplength=740, padx=8, pady=7)
        self.detail.pack(side="bottom", fill="x", before=self.body)
        self.detail.bind("<Configure>", lambda e: self.detail.configure(
            wraplength=max(100, e.width - 2 * self.detail.winfo_pixels(self.detail.cget("padx")))))
        self.show(self.active)

    def show(self, title):
        self.active = title
        for name, tab in self.tabs.items():
            tab.configure(style="Accent.TButton" if name == title else "TButton")
        for child in self.body.winfo_children():
            child.destroy()
        headings, _ = REFERENCE[title]
        self.headings = headings
        self.tree = table(self.body, headings, [max(85, 690 // len(headings))] * len(headings),
                          fit_page_contents=True)
        self.tree.bind("<<TreeviewSelect>>", self.describe)
        self.query.set("")
        self.load_books()

    def load_books(self, selected=None):
        try:
            rows = self.pdfs.list_books(self.active)
        except (OSError, sqlite3.Error) as exc:
            messagebox.showerror("无法读取 PDF 目录", str(exc), parent=self.frame)
            rows = []
        names = Counter(name.casefold() for _, name in rows)
        self.books = {
            (f"{name} · {digest[:10]}" if names[name.casefold()] > 1 else name): digest
            for digest, name in rows
        }
        self.pdf_menu.configure(values=tuple(self.books), state="readonly" if rows else "disabled")
        self.open_button.state(["!disabled"] if rows else ["disabled"])
        self.remove_button.state(["!disabled"] if rows else ["disabled"])
        default = next(iter(self.books), "此栏目暂无 PDF")
        self.pdf_name.set(next((name for name, digest in self.books.items() if digest == selected), default))

    def import_pdf(self):
        source = filedialog.askopenfilename(
            parent=self.frame, title=f"导入「{self.active}」的参考资料",
            filetypes=[("PDF 文档", "*.pdf")],
        )
        if not source:
            return
        try:
            digest, added = self.pdfs.add(self.active, source)
        except (OSError, ValueError, sqlite3.Error) as exc:
            messagebox.showerror("无法导入 PDF", str(exc), parent=self.frame)
            return
        self.load_books(selected=digest)
        if not added:
            messagebox.showinfo("资料已在此栏目", "已选中之前导入的同一份 PDF。", parent=self.frame)

    def remove_pdf(self):
        name = self.pdf_name.get()
        digest = self.books.get(name)
        if not digest or not messagebox.askyesno("删除 PDF",
                f"从「{self.active}」移除「{name}」？其他栏目仍可使用各自的引用，原始文件会保留。",
                parent=self.frame):
            return
        try:
            self.pdfs.remove(self.active, digest)
        except (OSError, ValueError, sqlite3.Error) as exc:
            messagebox.showerror("无法删除 PDF", str(exc), parent=self.frame)
        self.load_books()

    def open_pdf(self):
        selected = self.books.get(self.pdf_name.get())
        if selected is None:
            return
        try:
            self.pdfs.open(selected)
        except (OSError, ValueError) as exc:
            messagebox.showerror("无法打开 PDF", f"请检查本机的 PDF 阅读器。\n{exc}", parent=self.frame)

    def refresh(self):
        term = self.query.get().strip().casefold()
        self.tree.delete(*self.tree.get_children())
        for row in REFERENCE[self.active][1]:
            if term in " ".join(row).casefold():
                self.tree.insert("", "end", values=row)
        ui.fit_table_columns(self.tree)
        self.tree.xview_moveto(0)
        rows = self.tree.get_children()
        if rows:
            self.tree.selection_set(rows[0])
        self.detail.configure(text="" if rows else "未找到匹配项。")

    def describe(self, _):
        selected = self.tree.selection()
        if selected:
            values = self.tree.item(selected[0], "values")
            self.detail.configure(text="   ·   ".join(f"{h}：{v}" for h, v in zip(self.headings, values)))
