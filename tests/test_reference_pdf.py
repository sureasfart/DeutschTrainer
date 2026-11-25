"""Check managed reference materials using isolated source and data directories."""
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reference_pdf import ReferencePDFs


def pdf_bytes(title):
    """Make a single blank page with a distinct title and a valid xref table."""
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 100 100]>>",
        b"<</Title(" + title.encode("ascii") + b")>>",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(b"xref\n0 5\n0000000000 65535 f \n")
    for offset in offsets:
        data.extend(f"{offset:010} 00000 n \n".encode())
    data.extend(f"trailer\n<</Size 5/Root 1 0 R/Info 4 0 R>>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(data)


class ReferenceFilesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.saved = self.folder / "managed"
        self.pdfs = ReferencePDFs(self.saved)
        self.source = self.folder / "语法资料.PDF"
        self.source.write_bytes(pdf_bytes("first"))

    def test_restart_original_moves_and_default_reader(self):
        key, added = self.pdfs.add("固定搭配", self.source)
        self.assertTrue(added)
        self.source.unlink()
        reopened = ReferencePDFs(self.saved)
        self.assertEqual(reopened.list_books("固定搭配"), [(key, self.source.name)])
        # Windows runners can expose the temporary directory through a short path.
        managed = (self.saved / (key + ".pdf")).resolve()
        self.assertEqual(managed.read_bytes(), pdf_bytes("first"))
        with patch("reference_pdf.sys.platform", "win32"), patch.object(os, "startfile", create=True) as launch:
            reopened.open(key)
            launch.assert_called_once_with(managed, "open")
        managed.unlink()
        with self.assertRaises(FileNotFoundError):
            reopened.open(key)
        with self.assertRaises(ValueError):
            reopened.open("../../outside.pdf")

    def test_deduplication_cross_section_and_same_name(self):
        first, _ = self.pdfs.add("常见介词用法", self.source)
        alternate = self.source.with_name("renamed.pdf")
        alternate.write_bytes(self.source.read_bytes())
        self.assertEqual(self.pdfs.add("常见介词用法", alternate), (first, False))
        self.assertEqual(self.pdfs.add("固定搭配", alternate), (first, True))
        self.assertEqual(len(list(self.saved.glob("*.pdf"))), 1)
        self.source.write_bytes(pdf_bytes("second"))
        other, added = self.pdfs.add("常见介词用法", self.source)
        self.assertTrue(added)
        self.assertNotEqual(first, other)
        self.assertCountEqual(self.pdfs.list_books("常见介词用法"),
                              [(first, self.source.name), (other, self.source.name)])
        self.assertEqual(self.pdfs.list_books("固定搭配"), [(first, alternate.name)])

    def test_remove_only_last_reference_deletes_managed_copy(self):
        key, _ = self.pdfs.add("动词", self.source)
        self.pdfs.add("固定搭配", self.source)
        self.pdfs.remove("动词", key)
        self.assertEqual(self.pdfs.list_books("动词"), [])
        self.assertTrue((self.saved / (key + ".pdf")).is_file())
        self.pdfs.remove("固定搭配", key)
        self.assertFalse((self.saved / (key + ".pdf")).exists())
        self.assertTrue(self.source.is_file())
        self.assertFalse(ReferencePDFs(self.saved).list_books("固定搭配"))

    def test_invalid_files_leave_no_books(self):
        for invalid in (b"not a PDF", b"%PDF-1.7\ntruncated", b"%PDF-1.7\nstartxref\n99999\n%%EOF"):
            self.source.write_bytes(invalid)
            with self.assertRaises(ValueError):
                self.pdfs.add("固定搭配", self.source)
        self.assertFalse(self.pdfs.list_books("固定搭配"))
        self.assertFalse(list(self.saved.glob("*.part")))
        self.assertFalse(list(self.saved.glob("*.pdf")))

    def test_concurrent_identical_imports(self):
        with ThreadPoolExecutor(max_workers=2) as workers:
            jobs = [workers.submit(self.pdfs.add, "固定搭配", self.source) for _ in range(2)]
            results = [job.result() for job in jobs]
        self.assertCountEqual([added for _, added in results], [True, False])
        self.assertEqual(len(self.pdfs.list_books("固定搭配")), 1)


if __name__ == "__main__":
    unittest.main()
