"""Windows DPI awareness and Tk logical-to-physical sizing."""

import ctypes
import sys


def enable_high_dpi():
    """Set the process default before constructing the first Tk window."""
    if sys.platform != "win32":
        return
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    try:
        set_context = user32.SetProcessDpiAwarenessContext
        set_context.argtypes = [ctypes.c_void_p]
        set_context.restype = ctypes.c_int
        if set_context(-4) or ctypes.get_last_error() == 5:  # PMv2 or already set
            return
    except AttributeError:
        pass
    try:
        set_awareness = ctypes.WinDLL("shcore").SetProcessDpiAwareness
        set_awareness.argtypes = [ctypes.c_int]
        set_awareness.restype = ctypes.c_long
        if set_awareness(2) in (0, -2147024891):  # Windows 8.1 PMv1 / E_ACCESSDENIED
            return
    except (OSError, AttributeError):
        pass
    user32.SetProcessDPIAware()  # System DPI on older Windows


def _window_dpi(root):
    if sys.platform == "win32":
        try:
            getter = ctypes.windll.user32.GetDpiForWindow
            getter.argtypes = [ctypes.c_void_p]
            getter.restype = ctypes.c_uint
            dpi = getter(root.winfo_id())
            if dpi:
                return dpi
        except AttributeError:
            pass
    return round(root.winfo_fpixels("1i"))


def px(widget, value):
    """Convert a distance specified in logical 96-dpi pixels."""
    root = widget.winfo_toplevel()._root()
    dpi = getattr(root, "_layout_dpi", None) or _window_dpi(root)
    return round(value * max(1.0, dpi / 96.0))


def watch_dpi(root, refresh):
    """Update point-sized text and pixel metrics when the monitor DPI changes."""
    def synchronize():
        dpi = _window_dpi(root)
        if dpi == getattr(root, "_layout_dpi", None):
            return
        root._layout_dpi = dpi
        if sys.platform == "win32":
            root.tk.call("tk", "scaling", dpi / 72.0)
        refresh()

    synchronize()
    if sys.platform == "win32":
        def on_configure(event):
            if event.widget is root:
                synchronize()
        root.bind("<Configure>", on_configure, add="+")
