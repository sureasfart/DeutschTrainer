"""Launch the real Windows desktop executable with a temporary profile."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time


def main(executable):
    ui = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    with tempfile.TemporaryDirectory() as profile:
        env = dict(os.environ, LOCALAPPDATA=profile)
        app = subprocess.Popen([executable], env=env)
        windows = []

        @callback
        def find_window(hwnd, unused):
            pid = wintypes.DWORD()
            ui.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == app.pid and ui.IsWindowVisible(hwnd):
                title = ctypes.create_unicode_buffer(256)
                ui.GetWindowTextW(hwnd, title, len(title))
                if title.value == "词间 · 英德学习手册":
                    windows.append(hwnd)
            return True

        try:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and not windows:
                if app.poll() is not None:
                    raise RuntimeError("Desktop application exited during launch")
                ui.EnumWindows(find_window, 0)
                time.sleep(.2)
            assert windows, "Desktop window did not appear"
            ui.PostMessageW(windows[0], 0x0010, 0, 0)
            assert app.wait(timeout=20) == 0
            db = sqlite3.connect((Path(profile) / "DeutschTrainer" / "trainer.sqlite3").as_uri()+"?mode=ro", uri=True)
            try:
                counts = dict(db.execute("SELECT library_id, count(*) FROM cards GROUP BY library_id"))
                assert counts["default"] == 1077 and counts["de-noun-forms"] == 171442
                assert [counts["wh-" + level] for level in ("A1", "A2", "B1", "B2")] == [680, 775, 2220, 2238]
            finally:
                db.close()
        finally:
            if app.poll() is None:
                app.terminate()
                app.wait()


if __name__ == "__main__":
    main(sys.argv[1])
