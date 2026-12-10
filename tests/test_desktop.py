"""Exercise the desktop flows against a temporary database (requires a display)."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import font as tkfont, ttk
from types import SimpleNamespace
from unittest.mock import patch
import ui_common as ui

from main import TrainerApp, bilingual_pack, open_store
from learning_data import REFERENCE, VERB_FEATURES, study_cards
from noun_data import full_noun_cards, noun_cards
from practice import german_answers
from storage import Store
from ui_common import CATEGORIES, DIRECTIONS


class DesktopFlow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "learning.db"
        store = Store(self.path, [*noun_cards(), *study_cards()])
        self.root = tk.Tk()
        self.root.withdraw()
        self.callback_errors = []
        self.root.report_callback_exception = lambda _, exc, tb: self.callback_errors.append(exc)
        self.app = TrainerApp(self.root, store)
        self.root.update()
        self.addCleanup(self.app.close)

    def test_wordhoard_upgrade_and_practice(self):
        store = self.app.store
        original = store.create_library("A1 · Wordhoard")
        card = store.save_card(dict(category="noun", english="book", german="das Buch"))
        store.record(card, "en-de", "answer", False)
        pack = Path(__file__).resolve().parents[1] / "data" / "wordhoard-cards.csv"
        store.install_wordhoard(pack)
        self.assertEqual(store.active_library, original)
        self.assertEqual(store.stats()["pending"], 1)
        self.app.refresh_libraries()
        self.app.library_name.set("A1 · Wordhoard（2）")
        self.app.switch_library()
        practice = self.app.practice
        practice.kind.set("形容词")
        practice.reset()
        self.assertEqual(practice.current["category"], "adj")
        practice.direction.set("德语 → 英语")
        practice.reset()
        self.assertTrue(practice.current["english"])
        practice.direction.set("德语词形")
        practice.noun_mode.set("只填复数")
        practice.reset()
        self.assertEqual(practice.total, 100)
        item = practice.current["id"]
        store.delete_card(item)
        store.install_wordhoard(pack)
        self.assertEqual(store.card_page(None, "", 0, 1)[0], 679)

    def test_full_packs_noun_drill_search_and_restart(self):
        store = self.app.store
        store.install_course_data(bilingual_pack(), full_noun_cards())
        self.assertEqual(len(store.cards()), 1077)
        self.app.refresh_libraries()
        self.app.practice.kind.set("名词")
        self.app.practice.reset()
        picker = self.app.practice.filter_widgets["noun_mode"]
        picker.set("只填冠词")
        picker.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.app.show_practice()
        self.assertEqual(store.active_library, "default")
        self.assertEqual(self.app.practice.noun_mode.get(), "只填冠词")
        self.app.practice.kind.set("动词")
        self.app.practice.reset()
        self.assertEqual(self.app.practice.current["category"], "verb")
        self.app.library_name.set("德语名词 · 冠词与复数")
        self.app.switch_library()
        practice = self.app.practice
        self.assertEqual(practice.direction.get(), "德语词形")
        for mode, suffix in (("只填冠词", ".article"), ("只填复数", ".bareplural")):
            practice.noun_mode.set(mode)
            practice.reset()
            self.assertEqual(practice.total, 100)
            self.assertTrue(practice.current["id"].endswith(suffix))
            self.assertTrue(all(c["english"] == "" and c["id"].startswith("de-noun:")
                                for c in [practice.current, *practice.deck]))
        practice.answer.set("wrong")
        practice.submit()
        self.app.show_practice(store.mistakes())
        self.assertEqual(self.app.practice.current["direction"], "de-form")
        self.app.practice.answer.set(self.app.practice.accepted[0])
        self.app.practice.submit()
        self.assertEqual(store.stats(), {"today": 2, "correct": 1, "pending": 0})
        self.app.show_library()
        lib = self.app.library
        self.root.deiconify()
        tree = lib.tree
        self.root.update()
        scrollbar = next(w for w in tree.master.winfo_children()
                         if isinstance(w, ttk.Scrollbar) and str(w.cget("orient")) == "horizontal")
        self.assertEqual(tuple(tree["displaycolumns"]), ("c0", "c2", "c3", "c4"))
        first_id = tree.get_children()[0]
        self.assertEqual(tree.set(first_id, "c4"), lib.rows[first_id]["answer"].replace("|", " / "))
        for logical_width, overflow in ((1350, False), (775, True), (1350, False)):
            self.root.geometry(f"{ui.px(self.root, logical_width)}x{ui.px(self.root, 650)}")
            self.root.update()
            self.assertEqual(bool(scrollbar.winfo_ismapped()), overflow)
            if overflow:
                self.drag_scrollbar_right(tree, scrollbar)
        tree.yview_moveto(1)
        self.root.update()
        self.assertTrue(tree.bbox(tree.get_children()[-1]))
        self.assertEqual(tree.yview()[1], 1)
        ids = set(lib.rows)
        self.assertEqual(len(ids), lib.page_size)
        lib.forward.invoke()
        self.assertTrue(ids.isdisjoint(lib.rows))
        lib.query.set("Band")
        self.assertEqual(lib.offset, 0)
        self.assertEqual(set(lib.rows["de-noun:Band.article"]["answer"].split("|")), {"der", "die", "das"})
        store.delete_card("de-noun:Band.article")
        self.app.library_name.set("默认词库")
        self.app.switch_library()
        self.app.show_practice()
        self.assertEqual(self.app.practice.current["category"], "verb")
        self.assertEqual(store.stats()["today"], 0)
        self.app.library_name.set("德语名词 · 冠词与复数")
        self.app.switch_library()
        self.assertEqual(self.app.practice.noun_mode.get(), "只填复数")
        reopened = open_store(self.path)
        try:
            self.assertEqual(reopened.stats(), store.stats())
            self.assertFalse(any(r["id"] == "de-noun:Band.article" for r in reopened.card_page("noun", "Band", 0, 200)[2]))
            reopened.delete_library("de-noun-forms")
        finally:
            reopened.close()
        reopened = open_store(self.path)
        try:
            self.assertEqual([key for key, _ in reopened.libraries()], ["default", "wh-A1", "wh-A2", "wh-B1", "wh-B2"])
        finally:
            reopened.close()
        self.assertFalse(self.callback_errors)

    def test_library_scrollbar_reaches_full_prompt(self):
        store = self.app.store
        prompt = "补全例句。\n" + "Wir sprechen über das Wochenende. " * 5 + "最后一个词"
        store.save_card(dict(id="long-row", category="phrase", english="unique scroll sample",
                             german="das Wochenende", prompt=prompt, answer="über"))
        self.root.deiconify()
        self.root.geometry("825x620")
        self.app.show_library()
        lib = self.app.library
        lib.query.set("unique scroll sample")
        self.root.update()
        tree = lib.tree
        scrollbar = next(w for w in tree.master.winfo_children()
                         if isinstance(w, ttk.Scrollbar) and str(w.cget("orient")) == "horizontal")
        text = tree.set("long-row", "c3")
        self.assertEqual(text, " ".join(prompt.split()))
        font = tkfont.Font(root=tree, font=ttk.Style(tree).lookup("Treeview", "font"))
        self.assertGreaterEqual(tree.column("c3", "width"), font.measure(text))
        self.drag_scrollbar_right(tree, scrollbar)

    def drag_scrollbar_right(self, tree, scrollbar):
        self.assertLess(scrollbar.get()[1], 1.0)
        y = scrollbar.winfo_height() // 2
        start = next(x for x in range(scrollbar.winfo_width()) if scrollbar.identify(x, y) == "thumb")
        scrollbar.event_generate("<ButtonPress-1>", x=start + 2, y=y)
        scrollbar.event_generate("<B1-Motion>", x=scrollbar.winfo_width() - 2, y=y)
        scrollbar.event_generate("<ButtonRelease-1>", x=scrollbar.winfo_width() - 2, y=y)
        self.root.update()
        self.assertGreater(tree.xview()[0], 0)
        self.assertEqual(tree.xview()[1], 1.0)
        x, _, width, _ = tree.bbox(tree.get_children()[0], tree["columns"][-1])
        self.assertLessEqual(x + width, tree.winfo_width())

    def test_practice_review_and_restart(self):
        practice = self.app.practice
        practice.kind.set(CATEGORIES["verb"])
        practice.tense.set("Perfekt")
        practice.person.set("du")
        practice.reset()
        card = practice.current
        self.assertEqual(VERB_FEATURES[card["id"]], ("Perfekt", "du"))
        practice.answer.set("wrong")
        event = SimpleNamespace(widget=practice.input_widgets[0])
        self.assertEqual(self.app.enter(event), "break")
        self.assertIn(german_answers(card)[0], practice.result.cget("text"))
        self.assertIs(practice.current, card)
        feedback = SimpleNamespace(widget=practice.result)
        self.app.enter(feedback)  # Holding the same key cannot skip the correction.
        self.assertIs(practice.current, card)
        self.app.release_enter(feedback)
        self.app.enter(feedback)
        self.assertIsNot(practice.current, card)
        self.app.release_enter(feedback)
        self.assertEqual(self.app.store.stats(), {"today": 1, "correct": 0, "pending": 1})
        self.app.show_mistakes()
        self.app.show_practice(self.app.store.mistakes())
        review = self.app.practice
        self.assertEqual(review.current["id"], card["id"])
        review.answer.set(german_answers(review.current)[0])
        self.app.enter(SimpleNamespace(widget=review.input_widgets[0]))
        self.assertFalse(review.current)
        self.assertIn("答对", review.result.cget("text"))
        copy = Store(self.path, [])
        try:
            self.assertEqual(copy.stats(), {"today": 2, "correct": 1, "pending": 0})
            self.assertEqual(copy.mistakes(), [])
        finally:
            copy.close()
        self.app.show_practice()
        reverse = self.app.practice
        reverse.direction.set(DIRECTIONS["de-en"])
        reverse.reset()
        old = reverse.current
        next(w for w in reverse.input_widgets if w.cget("text") == old["english"]).invoke()
        self.assertIsNot(reverse.current, old)
        self.assertIn(old["english"], reverse.result.cget("text"))
        reverse.choose(old, old["english"])
        self.assertEqual(self.app.store.stats()["correct"], 2)
        wrong = next(w for w in reverse.input_widgets if w.cget("text") != reverse.current["english"])
        wrong.invoke()
        self.assertTrue(reverse.graded)
        self.assertIn(reverse.current["english"], reverse.result.cget("text"))
        self.app.enter(SimpleNamespace(widget=reverse.result))
        self.assertFalse(reverse.graded)
        self.assertEqual(self.app.store.stats(), {"today": 4, "correct": 2, "pending": 1})
        self.root.update()
        self.assertFalse(self.callback_errors)

    def test_switch_libraries_restores_filters_and_rejects_stale_callbacks(self):
        first = self.app.practice
        first.kind.set(CATEGORIES["verb"])
        first.tense.set("Präsens")
        first.person.set("ihr")
        first.reset()
        old_card = first.current
        self.assertTrue(first.filter_widgets["tense"].instate(["readonly"]))
        self.assertEqual(VERB_FEATURES[old_card["id"]], ("Präsens", "ihr"))
        old_name = self.app.library_name.get()
        self.app.store.create_library("独立测试库", seed=True)
        self.app.refresh_libraries()
        self.app.show_practice()
        other = self.app.practice
        self.assertTrue(any(c["id"] == old_card["id"] for c in other.cards))
        self.assertEqual(other.kind.get(), "全部类型")
        self.assertEqual(other.person.get(), "全部人称")
        self.assertTrue(other.filter_widgets["tense"].instate(["disabled"]))
        self.assertFalse(other.filter_widgets["tense"].grid_info())
        # Delayed callbacks from the previous library refer to a destroyed practice frame.
        first.answer.set(german_answers(old_card)[0])
        first.submit()
        first.choose(old_card, german_answers(old_card)[0])
        self.assertEqual(self.app.store.stats()["today"], 0)
        other.kind.set(CATEGORIES["phrase"])
        other.direction.set(DIRECTIONS["de-en"])
        other.reset()
        current = other.current
        correct = next(w for w in other.input_widgets if w.cget("text") == current["english"])
        correct.invoke()
        self.assertEqual(self.app.store.stats()["today"], 1)
        self.app.library_name.set(old_name)
        self.app.switch_library()
        restored = self.app.practice
        self.assertEqual((restored.kind.get(), restored.direction.get(), restored.tense.get(), restored.person.get()),
                         (CATEGORIES["verb"], DIRECTIONS["en-de"], "Präsens", "ihr"))
        self.assertEqual(self.app.store.stats()["today"], 0)
        self.app.library_name.set("独立测试库")
        self.app.switch_library()
        self.assertEqual(self.app.practice.kind.get(), CATEGORIES["phrase"])
        self.assertEqual(self.app.practice.direction.get(), DIRECTIONS["de-en"])
        self.assertEqual(self.app.store.stats()["today"], 1)
        self.assertFalse(self.callback_errors)

    def test_return_key_events_record_each_answer_once(self):
        practice = self.app.practice
        practice.kind.set(CATEGORIES["verb"])
        practice.reset()
        self.root.deiconify()
        self.root.update()
        entry = practice.input_widgets[0]
        entry.focus_force()
        self.root.update()
        practice.answer.set(german_answers(practice.current)[0])
        entry.event_generate("<KeyPress-Return>")
        self.root.update()
        new_entry = practice.input_widgets[0]
        self.assertIsNot(entry, new_entry)
        new_entry.event_generate("<KeyRelease-Return>")
        self.root.update()
        new_entry.insert(0, "wrong")
        new_entry.event_generate("<KeyPress-Return>")
        self.root.update()
        correction = practice.current
        practice.result.event_generate("<KeyPress-Return>")
        self.root.update()
        self.assertIs(practice.current, correction)
        practice.result.event_generate("<KeyRelease-Return>")
        practice.result.event_generate("<KeyPress-Return>")
        self.root.update()
        self.assertIsNot(practice.current, correction)
        self.assertEqual(self.app.store.stats(), {"today": 2, "correct": 1, "pending": 1})
        self.assertFalse(self.callback_errors)

    def test_verb_controls_visibility_in_practice_and_mixed_review(self):
        practice = self.app.practice

        def assert_controls(screen, visible, editable):
            for key in ("tense", "person"):
                selector = screen.filter_widgets[key]
                self.assertEqual(bool(screen.filter_labels[key].grid_info()), visible)
                self.assertEqual(bool(selector.grid_info()), visible)
                self.assertEqual(selector.instate(["disabled"]), not editable)

        assert_controls(practice, False, False)
        practice.kind.set(CATEGORIES["verb"])
        practice.tense.set("Perfekt")
        practice.person.set("du")
        practice.reset()
        assert_controls(practice, True, True)
        practice.direction.set(DIRECTIONS["de-en"])
        practice.reset()
        assert_controls(practice, True, False)
        for category in ("prep", "phrase", "noun"):
            practice.kind.set(CATEGORIES[category])
            practice.reset()
            assert_controls(practice, False, False)
        practice.kind.set(CATEGORIES["verb"])
        practice.direction.set(DIRECTIONS["en-de"])
        practice.reset()
        assert_controls(practice, True, True)
        self.assertEqual(VERB_FEATURES[practice.current["id"]], ("Perfekt", "du"))
        verb = practice.current.copy()
        noun = next(c for c in practice.cards if c["category"] == "noun")
        self.app.show_practice([dict(noun, direction="en-de"), verb, dict(noun, direction="de-en")])
        review = self.app.practice
        assert_controls(review, False, False)
        review.answer.set(review.accepted[0])
        review.submit()
        assert_controls(review, True, False)
        self.assertEqual((review.tense.get(), review.person.get()), ("Perfekt", "du"))
        review.answer.set(review.accepted[0])
        review.submit()
        assert_controls(review, False, False)
        self.app.show_practice()
        self.assertEqual(self.app.practice.kind.get(), CATEGORIES["verb"])
        self.assertEqual(VERB_FEATURES[self.app.practice.current["id"]], ("Perfekt", "du"))
        self.assertFalse(self.callback_errors)

    def test_six_tenses_and_noun_specials(self):
        practice = self.app.practice
        practice.kind.set("动词")
        practice.person.set("du")
        for tense, expected in (("Präsens", "gehst"), ("Präteritum", "gingst"), ("Perfekt", "bist gegangen"),
                                ("Plusquamperfekt", "warst gegangen"), ("Futur I", "wirst gehen"),
                                ("Futur II", "wirst gegangen sein")):
            practice.tense.set(tense)
            practice.reset()
            group = [practice.current, *practice.deck]
            self.assertEqual(len(group), 12)
            self.assertEqual(next(c["answer"] for c in group if c["german"] == "gehen"), expected)
        practice.kind.set("名词")
        for mode, expected in (("只填冠词", "das"), ("只填复数", "Bücher")):
            practice.noun_mode.set(mode)
            practice.reset()
            group = [practice.current, *practice.deck]
            self.assertEqual(len(group), 39)
            card = next(c for c in group if c["german"] == "das Buch")
            self.assertEqual(card["answer"], expected)
            self.assertNotIn("das Buch", card["prompt"])
            practice.answer.set("wrong")
            practice.submit()
            self.app.show_practice(self.app.store.mistakes())
            review = self.app.practice
            self.assertEqual(review.noun_mode.get(), mode)
            self.app.show_practice()
            practice = self.app.practice

    def test_normal_noun_exercises_and_choice_focus(self):
        self.root.deiconify()
        self.root.update()
        self.root.focus_force()
        practice = self.app.practice
        practice.kind.set("名词")
        practice.noun_mode.set("正常题型")
        practice.reset()
        cards = [practice.current, *practice.deck]
        self.assertEqual(len(cards), 78)
        self.assertTrue(all(c["id"].endswith((".singular", ".plural")) for c in cards))
        self.app.show_practice()
        practice = self.app.practice
        self.assertEqual(practice.noun_mode.get(), "正常题型")
        practice.direction.set("德语 → 英语")
        practice.reset()
        self.root.update()
        focus = self.root.focus_get()
        self.assertNotIn(focus, practice.input_widgets)
        self.assertEqual(focus.tk_focusNext(), practice.input_widgets[0])
        correct = next(b for b in practice.input_widgets if b.cget("text") == practice.current["english"])
        correct.invoke()
        self.root.update()
        self.assertNotIn(self.root.focus_get(), practice.input_widgets)
        self.assertEqual(self.app.store.stats()["correct"], 1)

    def test_delete_current_library_cancel_then_confirm(self):
        own = self.app.store.create_library("待删除")
        self.app.refresh_libraries()
        self.app.show_library()
        delete = next(w for w in self.app.body.winfo_children()
                      if w.winfo_class() == "TButton" and w.cget("text") == "删除当前词库")
        with patch("main.messagebox.askyesno", return_value=False):
            delete.invoke()
        self.assertEqual(self.app.store.active_library, own)
        with patch("main.messagebox.askyesno", return_value=True):
            delete.invoke()
        self.assertEqual(self.app.library_name.get(), "默认词库")
        self.assertNotIn("待删除", self.app.library_ids)

    def test_empty_library_links_to_editor(self):
        self.app.store.create_library("新空库")
        self.app.refresh_libraries()
        self.app.show_practice()
        empty = self.app.practice
        self.assertIsNone(empty.current)
        action = next(w for w in empty.box.winfo_children() if w.winfo_class() == "TButton")
        self.assertEqual(action.cget("text"), "添加或导入词条")
        action.invoke()
        self.assertEqual(self.app.active_page, "词库管理")
        self.assertFalse(self.callback_errors)

    def test_theme_preserves_work_and_is_shared_across_libraries(self):
        practice = self.app.practice
        question = practice.current
        practice.answer.set("partially typed")
        combo = practice.filter_widgets["category"]
        self.root.tk.call("ttk::combobox::PopdownWindow", str(combo))
        self.app.theme_buttons["dark"].invoke()
        self.assertEqual(self.app.theme, "dark")
        self.assertEqual(practice.box.cget("bg"), ui.WHITE)
        self.assertIs(practice.current, question)
        self.assertEqual(practice.answer.get(), "partially typed")
        practice.submit()
        correction = practice.result.cget("text")
        self.app.change_theme("light")
        self.assertEqual(practice.result.cget("text"), correction)
        self.assertEqual(practice.result.cget("fg"), ui.RUST)
        self.app.change_theme("dark")
        self.app.store.create_library("主题测试")
        reopened = Store(self.path)
        try:
            self.assertEqual(reopened.get_theme(), "dark")
        finally:
            reopened.close()
        self.assertFalse(self.callback_errors)

    def test_reference_pdf_import_from_page(self):
        from test_reference_pdf import pdf_bytes
        source = Path(self.temp.name) / "搭配手册.pdf"
        source.write_bytes(pdf_bytes("collocations"))
        self.app.show_reference()
        ref = self.app.reference
        ref.show("固定搭配")
        with patch("library_ui.filedialog.askopenfilename", return_value=str(source)):
            ref.import_pdf()
        self.assertEqual(ref.pdf_name.get(), source.name)
        self.app.show_library()
        self.app.show_reference()
        self.app.reference.show("固定搭配")
        self.assertEqual(self.app.reference.pdf_name.get(), source.name)
        with patch.object(self.app.reference.pdfs, "open") as reader:
            self.app.reference.open_pdf()
            reader.assert_called_once()
        with patch("library_ui.messagebox.askyesno", return_value=False):
            self.app.reference.remove_button.invoke()
        self.assertEqual(self.app.reference.pdf_name.get(), source.name)
        with patch("library_ui.messagebox.askyesno", return_value=True):
            self.app.reference.remove_button.invoke()
        self.assertFalse(self.app.reference.books)
        self.assertTrue(source.is_file())

    def test_reference_scrollbar_reaches_last_column(self):
        self.root.deiconify()
        self.root.geometry("825x620")
        self.app.show_reference()
        ref = self.app.reference
        for title in REFERENCE:
            with self.subTest(section=title):
                ref.show(title)
                self.root.update()
                scrollbar = next(w for w in ref.tree.master.winfo_children()
                                 if isinstance(w, ttk.Scrollbar) and str(w.cget("orient")) == "horizontal")
                self.drag_scrollbar_right(ref.tree, scrollbar)
                ref.query.set("unlikely-lookup-string")
                self.root.update()
                self.assertEqual(ref.tree.xview()[0], 0)

    def test_library_and_reference_search(self):
        self.app.show_library()
        library = self.app.library
        library.query.set("Buch")
        self.assertTrue(library.tree.get_children())
        self.app.show_reference()
        reference = self.app.reference
        for title, (_, rows) in REFERENCE.items():
            reference.show(title)
            self.root.update()
            self.assertEqual(len(reference.tree.get_children()), len(rows))
            reference.query.set(rows[0][0])
            self.assertTrue(reference.tree.get_children())
            reference.query.set("unlikely-lookup-string")
            self.assertFalse(reference.tree.get_children())
        self.root.update()
        self.assertFalse(self.callback_errors)


if __name__ == "__main__":
    unittest.main()
