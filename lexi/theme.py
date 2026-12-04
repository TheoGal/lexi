"""Light and dark (navy) looks, built on Tk's "clam" theme so every color is ours."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont, ttk

PALETTES = {
    "light": {
        "bg": "#eef0f6", "surface": "#ffffff", "field": "#ffffff", "border": "#aab1c7",
        "border_strong": "#7f88a6", "text": "#1a1e33", "muted": "#5d6584", "heading": "#dfe3ee",
        "button": "#e3e7f1", "button_hover": "#d4daea", "button_press": "#c6cde2",
        "accent": "#3446a8", "accent_hover": "#2b3b93", "accent_text": "#ffffff",
        "select": "#c9d3f5", "select_text": "#10142a", "stripe": "#f5f6fa", "trough": "#d9ddea",
        "tab": "#dfe3ee", "disabled": "#9aa0b5", "check": "#3446a8",
        "ok": "#1d8a45", "info": "#1f6fb2", "error": "#c4302b", "dim": "#737a94",
    },
    "dark": {
        "bg": "#181c3a", "surface": "#20254b", "field": "#141834", "border": "#3d4580",
        "border_strong": "#5862a6", "text": "#e7e9f7", "muted": "#a2a8cf", "heading": "#2a3060",
        "button": "#2c3264", "button_hover": "#363d76", "button_press": "#414989",
        "accent": "#ffc44d", "accent_hover": "#ffd27a", "accent_text": "#161a33",
        "select": "#3a4490", "select_text": "#ffffff", "stripe": "#1c2146", "trough": "#11152e",
        "tab": "#262b57", "disabled": "#6a71a0", "check": "#ffc44d",
        "ok": "#62d394", "info": "#7cbcff", "error": "#ff8080", "dim": "#8d94bd",
    },
}


_IMAGES: dict[str, tk.PhotoImage] = {}


def _hex(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    cx, cy = ax + t * dx, ay + t * dy
    return ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5


def _indicator(root, key, size, behind, kind, on, p, disabled=False):
    """Draws a checkbox or radio indicator, anti-aliased against the color behind it."""
    if key in _IMAGES:
        return _IMAGES[key]
    gap = round(size * 0.45)
    img = tk.PhotoImage(master=root, width=size + gap, height=size)
    bg = _hex(behind)
    accent = _hex(p["disabled"] if disabled else p["check"])
    border = _hex(p["border"] if disabled else p["border_strong"])
    field = _hex(p["field"])
    mark = _hex(p["accent_text"])
    c = (size - 1) / 2
    outer = size / 2 - 0.5
    radius = size * 0.22
    sw = max(1.0, size / 14)
    rows = []
    for y in range(size):
        row = []
        for x in range(size + gap):
            if x >= size:
                row.append(None)
                continue
            if kind == "radio":
                d = ((x - c) ** 2 + (y - c) ** 2) ** 0.5 - outer
            else:
                qx = max(abs(x - c) - (outer - radius), 0.0)
                qy = max(abs(y - c) - (outer - radius), 0.0)
                d = (qx * qx + qy * qy) ** 0.5 - radius
            cover = max(0.0, min(1.0, 0.5 - d))
            if cover <= 0:
                row.append(None)
                continue
            if on:
                col = accent
                if kind == "radio":
                    dot = max(0.0, min(1.0, 0.5 - (((x - c) ** 2 + (y - c) ** 2) ** 0.5 - size * 0.18)))
                    col = _mix(col, mark, dot)
                else:
                    pts = [(0.24, 0.52), (0.42, 0.70), (0.76, 0.32)]
                    pts = [(a * (size - 1), b * (size - 1)) for a, b in pts]
                    dm = min(_seg_dist(x, y, *pts[0], *pts[1]), _seg_dist(x, y, *pts[1], *pts[2]))
                    col = _mix(col, mark, max(0.0, min(1.0, sw + 0.5 - dm)))
            else:
                ring = max(0.0, min(1.0, 0.5 - (abs(d + sw / 2 + 0.25) - sw / 2)))
                col = _mix(field, border, ring)
            row.append(_mix(bg, col, cover))
        rows.append(row)
    for y, row in enumerate(rows):
        img.put("{" + " ".join("#%02x%02x%02x" % (px if px else bg) for px in row) + "}", to=(0, y))
        for x, px in enumerate(row):
            if px is None:
                img.transparency_set(x, y, True)
    _IMAGES[key] = img
    return img


def _indicator_elements(root, style, name, p):
    size = max(14, round(16 * root.winfo_fpixels("1i") / 96))
    for kind, widget in (("check", "Checkbutton"), ("radio", "Radiobutton")):
        for place, behind in (("surface", p["surface"]), ("top", p["bg"])):
            element = f"Lexi.{kind}.{place}.{name}"
            def img(on, dis=False):
                return _indicator(root, f"{element}.{on}.{dis}", size, behind,
                                  "radio" if kind == "radio" else "check", on, p, dis)
            if element not in style.element_names():
                style.element_create(element, "image", img(False),
                                     ("disabled", "selected", img(True, True)),
                                     ("disabled", img(False, True)),
                                     ("selected", img(True)))
            prefix = "Top." if place == "top" else ""
            style.layout(f"{prefix}T{widget}", [(f"{widget}.padding", {"sticky": "nswe", "children": [
                (element, {"side": "left", "sticky": ""}),
                (f"{widget}.focus", {"side": "left", "sticky": "w", "children": [
                    (f"{widget}.label", {"sticky": "nswe"})]})]})])


def apply(root: tk.Tk, name: str) -> dict:
    p = PALETTES.get(name, PALETTES["light"])
    style = ttk.Style(root)
    style.theme_use("clam")

    for fname in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            f = tkfont.nametofont(fname)
            f.configure(size=10)
        except tk.TclError:
            pass

    root.configure(background=p["bg"])
    style.configure(".", background=p["bg"], foreground=p["text"], bordercolor=p["border"],
                    lightcolor=p["bg"], darkcolor=p["bg"], troughcolor=p["trough"],
                    focuscolor=p["accent"], selectbackground=p["select"],
                    selectforeground=p["select_text"], insertcolor=p["text"],
                    fieldbackground=p["field"], arrowcolor=p["text"])
    style.map(".", foreground=[("disabled", p["disabled"])])

    style.configure("TFrame", background=p["bg"])
    style.configure("Surface.TFrame", background=p["surface"])
    style.configure("TLabel", background=p["bg"], foreground=p["text"])
    style.configure("Surface.TLabel", background=p["surface"], foreground=p["text"])
    style.configure("Muted.TLabel", background=p["surface"], foreground=p["muted"])
    style.configure("Status.TLabel", background=p["bg"], foreground=p["muted"])

    style.configure("TButton", background=p["button"], foreground=p["text"], bordercolor=p["border_strong"],
                    lightcolor=p["button"], darkcolor=p["button"], padding=(12, 5))
    style.map("TButton",
              background=[("disabled", p["bg"]), ("pressed", p["button_press"]), ("active", p["button_hover"])],
              lightcolor=[("disabled", p["bg"]), ("pressed", p["button_press"]), ("active", p["button_hover"])],
              darkcolor=[("disabled", p["bg"]), ("pressed", p["button_press"]), ("active", p["button_hover"])],
              bordercolor=[("disabled", p["border"]), ("focus", p["accent"])])
    style.configure("Accent.TButton", background=p["accent"], foreground=p["accent_text"],
                    bordercolor=p["accent"], lightcolor=p["accent"], darkcolor=p["accent"],
                    padding=(22, 6), font=(tkfont.nametofont("TkDefaultFont").actual("family"), 10, "bold"))
    style.map("Accent.TButton",
              background=[("disabled", p["button"]), ("pressed", p["accent_hover"]), ("active", p["accent_hover"])],
              lightcolor=[("disabled", p["button"]), ("active", p["accent_hover"])],
              darkcolor=[("disabled", p["button"]), ("active", p["accent_hover"])],
              foreground=[("disabled", p["disabled"])],
              bordercolor=[("disabled", p["border"])])

    for widget in ("TCheckbutton", "TRadiobutton"):
        style.configure(widget, background=p["surface"], foreground=p["text"],
                        indicatorbackground=p["field"], indicatorforeground=p["check"],
                        indicatormargin=(0, 2, 8, 2), padding=(2, 2), bordercolor=p["border_strong"],
                        upperbordercolor=p["border_strong"], lowerbordercolor=p["border_strong"])
        style.map(widget,
                  background=[("active", p["surface"])],
                  indicatorbackground=[("pressed", p["select"]), ("active", p["select"])],
                  indicatorforeground=[("disabled", p["disabled"])])
    _indicator_elements(root, style, name, p)
    style.configure("Top.TCheckbutton", background=p["bg"])
    style.map("Top.TCheckbutton", background=[("active", p["bg"])])

    for widget in ("TEntry", "TSpinbox", "TCombobox"):
        style.configure(widget, fieldbackground=p["field"], foreground=p["text"], bordercolor=p["border_strong"],
                        lightcolor=p["field"], darkcolor=p["field"], background=p["button"],
                        arrowcolor=p["text"], padding=(6, 4), insertcolor=p["text"])
        style.map(widget, bordercolor=[("focus", p["accent"])], lightcolor=[("focus", p["field"])],
                  fieldbackground=[("readonly", p["field"]), ("disabled", p["bg"])],
                  foreground=[("readonly", p["text"]), ("disabled", p["disabled"])],
                  background=[("active", p["button_hover"]), ("pressed", p["button_press"])],
                  selectbackground=[("readonly", p["field"])],
                  selectforeground=[("readonly", p["text"])])
    root.option_add("*TCombobox*Listbox.background", p["field"])
    root.option_add("*TCombobox*Listbox.foreground", p["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", p["select_text"])
    root.option_add("*TCombobox*Listbox.font", "TkDefaultFont")

    style.configure("TNotebook", background=p["bg"], bordercolor=p["border"], lightcolor=p["surface"],
                    darkcolor=p["surface"], tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=p["tab"], foreground=p["muted"], bordercolor=p["border"],
                    lightcolor=p["tab"], darkcolor=p["tab"], padding=(16, 6))
    style.map("TNotebook.Tab",
              background=[("selected", p["surface"]), ("active", p["button_hover"])],
              lightcolor=[("selected", p["surface"])],
              darkcolor=[("selected", p["surface"])],
              foreground=[("selected", p["text"])],
              expand=[("selected", (0, 2, 0, 0))])

    style.configure("TLabelframe", background=p["surface"], bordercolor=p["border"],
                    lightcolor=p["surface"], darkcolor=p["surface"], relief="solid")
    style.configure("TLabelframe.Label", background=p["surface"], foreground=p["accent"] if name == "light" else p["muted"],
                    font=(tkfont.nametofont("TkDefaultFont").actual("family"), 10, "bold"))

    style.configure("Treeview", background=p["field"], fieldbackground=p["field"], foreground=p["text"],
                    bordercolor=p["border_strong"], lightcolor=p["field"], darkcolor=p["field"], rowheight=26)
    style.map("Treeview", background=[("selected", p["select"])], foreground=[("selected", p["select_text"])])
    style.configure("Treeview.Heading", background=p["heading"], foreground=p["text"], bordercolor=p["border"],
                    lightcolor=p["heading"], darkcolor=p["heading"], relief="flat", padding=(6, 5),
                    font=(tkfont.nametofont("TkDefaultFont").actual("family"), 10, "bold"))
    style.map("Treeview.Heading", background=[("active", p["button_hover"])])

    style.configure("TProgressbar", background=p["accent"], troughcolor=p["trough"], bordercolor=p["border"],
                    lightcolor=p["accent"], darkcolor=p["accent"], thickness=10)
    style.configure("Vertical.TScrollbar", background=p["button"], troughcolor=p["field"],
                    bordercolor=p["border"], lightcolor=p["button"], darkcolor=p["button"],
                    arrowcolor=p["muted"], gripcount=0)
    style.map("Vertical.TScrollbar", background=[("active", p["button_hover"])])
    style.configure("TSeparator", background=p["border"])
    return p
