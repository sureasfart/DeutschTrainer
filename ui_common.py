"""Shared widgets for the desktop application."""
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

from display_support import px, watch_dpi


# Named roles keep controls, feedback, and the navigation bar consistent.
_PALETTES = {
    "light": dict(
        PAPER="#F2F6FA", WHITE="#FFFFFF", INK="#182E42", MUTED="#4A6174",
        TEAL="#086E78", DARK="#16364A", LINE="#A8BAC7", MINT="#DFEFF1",
        RUST="#9A431C", ON_ACCENT="#FBFFFF", PRESSED="#CADFE4", ACCENT_HOVER="#075A66",
        HEADING="#E7EEF4", NAV_TEXT="#F5FFFB", NAV_MUTED="#C3D2D6", NAV_ACTIVE="#7AE3C4",
        NAV_HOVER="#25444D", BRAND="#85E7CE", BRAND_LIGHT="#E9FFF7",
    ),
    "dark": dict(
        PAPER="#131C25", WHITE="#1C2935", INK="#EDF4F8", MUTED="#B1C2CE",
        TEAL="#6CD6CB", DARK="#0D1821", LINE="#607584", MINT="#24434A",
        RUST="#FFB28F", ON_ACCENT="#102A30", PRESSED="#31555C", ACCENT_HOVER="#95E7DA",
        HEADING="#283946", NAV_TEXT="#F2FBFA", NAV_MUTED="#BDCED7", NAV_ACTIVE="#87E4D1",
        NAV_HOVER="#253F4C", BRAND="#72D7C5", BRAND_LIGHT="#D7F1EE",
    ),
}
globals().update(_PALETTES["light"])
FONT = "Microsoft YaHei UI"
CATEGORIES = {"noun": "名词", "verb": "动词", "prep": "介词", "phrase": "固定搭配", "adj": "形容词"}
DIRECTIONS = {"en-de": "英语 → 德语", "de-en": "德语 → 英语", "de-form": "德语词形"}


def style_widgets(root):
    """Install the shared ttk styles and one monitor-DPI watcher for this root."""
    set_theme(root, getattr(root, "_theme_mode", "light"))


def set_theme(root, mode):
    """Recolor the existing Tk widget tree without replacing widgets or changing focus."""
    if mode not in _PALETTES:
        raise ValueError("主题必须是 light 或 dark")
    old = _PALETTES[getattr(root, "_theme_mode", "light")]
    new = _PALETTES[mode]
    root._theme_mode = mode
    globals().update(new)
    root.option_add("*Font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    for name, color in _class_colors(new).items():
        root.option_add("*" + name, color)
    for resource, role in (("background", "WHITE"), ("foreground", "INK"),
                           ("selectBackground", "TEAL"), ("selectForeground", "ON_ACCENT")):
        root.option_add("*TCombobox*Listbox." + resource, new[role])
    if not getattr(root, "_theme_installed", False):
        ttk.Style(root).theme_use("clam")
        root._theme_installed = True
        watch_dpi(root, lambda: _refresh_styles(root))
    _refresh_styles(root)
    _recolor_widgets(root, old, new)
    root.configure(background=new["PAPER"])


def _class_colors(c):
    return dict(background=c["PAPER"], foreground=c["INK"], disabledForeground=c["MUTED"],
                activeBackground=c["MINT"], activeForeground=c["INK"], selectColor=c["WHITE"],
                selectBackground=c["TEAL"], selectForeground=c["ON_ACCENT"], insertBackground=c["INK"],
                highlightColor=c["TEAL"], highlightBackground=c["LINE"])


def _refresh_styles(root):
    c = _PALETTES[root._theme_mode]
    style = ttk.Style(root)
    def p(value):
        return px(root, value)

    surface, ink, accent = c["WHITE"], c["INK"], c["TEAL"]
    paper, muted, line = c["PAPER"], c["MUTED"], c["LINE"]
    hover, pressed, on_accent = c["MINT"], c["PRESSED"], c["ON_ACCENT"]
    edge = [("disabled", line), ("focus", accent)]
    button_map = [("disabled", paper), ("pressed", pressed), ("active", hover)]
    text_map = [("disabled", muted)]
    style.configure(".", font=(FONT, 10), background=paper, foreground=ink, bordercolor=line,
                    darkcolor=line, lightcolor=surface, troughcolor=paper, focuscolor=accent,
                    selectbackground=accent, selectforeground=on_accent)
    style.map(".", background=[("disabled", paper), ("active", hover)], foreground=text_map,
              selectbackground=[("!focus", hover)], selectforeground=[("!focus", ink)])
    style.configure("TButton", background=surface, foreground=ink, padding=(p(12), p(6)),
                    borderwidth=p(1), bordercolor=line, lightcolor=surface, darkcolor=surface,
                    focusthickness=p(1), focuscolor=accent, relief="flat")
    style.map("TButton", background=button_map, foreground=text_map, bordercolor=edge,
              lightcolor=button_map, darkcolor=button_map)
    primary_map = [("disabled", paper), ("pressed", c["ACCENT_HOVER"]), ("active", c["ACCENT_HOVER"])]
    style.configure("Accent.TButton", foreground=on_accent, background=accent, bordercolor=accent,
                    lightcolor=accent, darkcolor=accent, focuscolor=on_accent)
    style.map("Accent.TButton", background=primary_map, foreground=text_map,
              lightcolor=primary_map, darkcolor=primary_map, bordercolor=[("disabled", line), ("focus", ink)])
    field_map = [("disabled", paper), ("readonly", surface)]
    for name in ("TEntry", "TCombobox"):
        style.configure(name, foreground=ink, background=surface, fieldbackground=surface,
                        bordercolor=line, lightcolor=surface, darkcolor=surface, insertcolor=ink,
                        padding=p(7), selectbackground=accent, selectforeground=on_accent)
        style.map(name, foreground=text_map, fieldbackground=field_map, background=button_map,
                  bordercolor=edge, lightcolor=[("focus", accent)])
    style.configure("TCombobox", padding=(p(7), p(5)), arrowsize=p(14), arrowcolor=muted)
    style.map("TCombobox", arrowcolor=[("disabled", muted), ("active", accent)])
    style.configure("ComboboxPopdownFrame", background=surface, bordercolor=line)
    line_height = tkfont.Font(root=root, family=FONT, size=10).metrics("linespace")
    style.configure("Treeview", rowheight=max(p(34), line_height + p(10)), background=surface,
                    fieldbackground=surface, foreground=ink, borderwidth=0)
    style.configure("Treeview.Heading", padding=(p(7), p(7)), background=c["HEADING"],
                    foreground=ink, font=(FONT, 10, "bold"), relief="flat")
    style.map("Treeview.Heading", background=button_map, foreground=text_map)
    style.map("Treeview", background=[("disabled", paper), ("selected", accent)],
              foreground=[("disabled", muted), ("selected", on_accent)], bordercolor=edge)
    for name in ("TRadiobutton", "TCheckbutton"):
        style.configure(name, background=paper, foreground=ink, indicatorbackground=surface,
                        indicatorforeground=ink, focuscolor=accent)
        style.map(name, background=button_map, foreground=text_map, bordercolor=edge,
                  indicatorbackground=[("disabled", paper), ("selected", accent), ("active", hover)],
                  indicatorforeground=[("selected", on_accent)])
    style.configure("TScrollbar", arrowsize=p(12), troughcolor=paper, background=line,
                    arrowcolor=ink, bordercolor=paper, lightcolor=line, darkcolor=line)
    style.map("TScrollbar", background=[("disabled", paper), ("pressed", muted), ("active", muted)])
    _rescale_children(root)


def _recolor_widgets(root, old, new):
    # Walk Tcl widget paths: ttk creates its dropdown listboxes outside tkinter's Python hierarchy.
    remap = {value.lower(): new[role] for role, value in old.items()}
    # Native Tk controls may store a named color or a platform default instead of a hex triplet.
    remap.update({"white": new["WHITE"], "black": new["INK"]})
    defaults = {"-" + key.lower(): value for key, value in _class_colors(new).items()}
    item_colors = {"-fill", "-outline", "-activefill", "-activeoutline", "-disabledfill", "-disabledoutline"}
    tkapp = root.tk

    def replacements(config, options):
        result = []
        for spec in config:
            if len(spec) < 5:
                continue
            option, current = str(spec[0]), str(spec[-1]).lower()
            if option not in options:
                continue
            target = remap.get(current)
            if target is None and current.startswith("system") and option in defaults:
                target = defaults[option]
            if target and target.lower() != current:
                result.extend((option, target))
        return result

    paths = [str(root)]
    while paths:
        path = paths.pop()
        kind = tkapp.call("winfo", "class", path)
        changes = replacements(tkapp.call(path, "configure"), defaults)
        if changes:
            tkapp.call(path, "configure", *changes)
        if kind == "Canvas":
            for item in tkapp.splitlist(tkapp.call(path, "find", "all")):
                changes = replacements(tkapp.call(path, "itemconfigure", item), item_colors)
                if changes:
                    tkapp.call(path, "itemconfigure", item, *changes)
        if kind == "Listbox":
            tkapp.call(path, "configure", "-background", new["WHITE"], "-foreground", new["INK"],
                       "-selectbackground", new["TEAL"], "-selectforeground", new["ON_ACCENT"])
        paths.extend(tkapp.splitlist(tkapp.call("winfo", "children", path)))


def _rescale_children(parent):
    for widget in parent.winfo_children():
        options = getattr(widget, "_logical_dimensions", {})
        if options:
            widget.configure(**{key: px(widget, val) for key, val in options.items()})
        widths = getattr(widget, "_logical_columns", {})
        if getattr(widget, "_fit_page_contents", False):
            fit_table_columns(widget)
        else:
            for col, width in widths.items():
                widget.column(col, width=px(widget, width), minwidth=px(widget, min(width, 64)))
        _rescale_children(widget)


def _sized(widget_type, parent, dimensions, kwargs):
    metrics = {key: kwargs[key] for key in dimensions if key in kwargs and isinstance(kwargs[key], int)}
    kwargs.update({key: px(parent, value) for key, value in metrics.items()})
    widget = widget_type(parent, **kwargs)
    widget._logical_dimensions = metrics
    return widget


def panel(parent, bg=None, **kwargs):
    kwargs["bg"] = bg or parent.cget("bg")
    return _sized(tk.Frame, parent, ("width", "height", "padx", "pady", "highlightthickness"), kwargs)


def label(parent, value, size=10, color=None, bold=False, **kwargs):
    kwargs.update(text=value, bg=parent.cget("bg"), fg=color or INK, font=(FONT, size, "bold" if bold else "normal"))
    kwargs.setdefault("anchor", "w")
    kwargs.setdefault("justify", "left")
    return _sized(tk.Label, parent, ("wraplength", "padx", "pady"), kwargs)


def button(parent, title, command, primary=False):
    return ttk.Button(parent, text=title, command=command,
                      style="Accent.TButton" if primary else "TButton")


def select(parent, variable, values, callback, width=12):
    combo = ttk.Combobox(parent, textvariable=variable, values=list(values),
                         state="readonly", width=width)
    combo.bind("<<ComboboxSelected>>", lambda _event: callback())
    return combo


def fit_table_columns(tree):
    font = tkfont.Font(root=tree, font=ttk.Style(tree).lookup("Treeview", "font"))
    padding = px(tree, 18)
    columns = tree._logical_columns
    widths = [px(tree, width) for width in columns.values()]
    measured = {}
    for item in tree.get_children():
        for i, text in enumerate(tree.item(item, "values")):
            if text not in measured:
                measured[text] = font.measure(text) + padding
            widths[i] = max(widths[i], measured[text])
    for col, width in zip(columns, widths):
        tree.column(col, width=width)


def table(parent, headings, widths, *, fit_page_contents=False):
    box = panel(parent, WHITE)
    box.pack(fill="both", expand=True)
    columns = tuple(f"c{i}" for i in range(len(headings)))
    tree = ttk.Treeview(box, columns=columns, show="headings", selectmode="browse")
    tree._logical_columns = dict(zip(columns, widths))
    tree._fit_page_contents = fit_page_contents
    for col, heading, width in zip(columns, headings, widths):
        tree.heading(col, text=heading, anchor="w")
        tree.column(col, width=px(parent, width), minwidth=px(parent, min(width, 64)), anchor="w",
                    stretch=not fit_page_contents)
    scroll_y = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    scroll_x = ttk.Scrollbar(box, orient="horizontal", command=tree.xview)
    def update_horizontal(first, last):
        scroll_x.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            scroll_x.grid_remove()
        else:
            scroll_x.grid()

    tree.configure(yscrollcommand=scroll_y.set,
                   xscrollcommand=update_horizontal if fit_page_contents else scroll_x.set)
    box.rowconfigure(0, weight=1)
    box.columnconfigure(0, weight=1)
    tree.grid(row=0, column=0, sticky="nsew")
    scroll_y.grid(row=0, column=1, sticky="ns")
    scroll_x.grid(row=1, column=0, sticky="ew")
    return tree


def search_row(parent, hint, on_change):
    row = panel(parent)
    row.pack(fill="x", pady=(0, px(parent, 12)))
    label(row, hint, color=MUTED).pack(side="left", padx=(0, px(parent, 9)))
    query = tk.StringVar()
    ttk.Entry(row, textvariable=query, width=26).pack(side="left", fill="x", expand=True)
    query.trace_add("write", lambda *_: on_change())
    return query, row
