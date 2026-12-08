"""The Lexi window."""

from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk

from . import APP_NAME, theme
from .theme import px
from .i18n import LANGUAGES, set_language, t
from .job import Event, Job
from .memory import NotFoundMemory
from .providers import DEFAULT_ENABLED, all_providers
from .settings import ProviderSetting, Settings

PROVIDERS = {p.id: p for p in all_providers()}
MODE_KEYS = ["priority", "best"]
THEME_KEYS = ["light", "dark"]
TXT_KEYS = ["never", "fallback", "always"]
FILTERS = [("all", None), ("saved", {"saved", "instrumental"}), ("not_found", {"not found"}),
           ("skipped", {"skipped"}), ("errors", {"error"})]
LEFT_WIDTH = 470
CHECK = "✔"


def _resource(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / name


def _sync_text(code: str) -> str:
    return t(f"sync.{code}") if code else ""


class App:
    def __init__(self, root: tk.Tk):
        theme.init_scale(root)
        self.root = root
        self.s = Settings.load()
        set_language(self.s.language)
        self.events: queue.Queue = queue.Queue()
        self.job: Job | None = None
        self.rows: dict[str, tuple[Event, str]] = {}
        self.counts: dict[str, int] = {}
        self.filter_key = "all"
        self.state = ("state.idle", {})

        icon = _resource("assets/lexi.ico")
        if sys.platform == "win32" and icon.exists():
            try:
                root.iconbitmap(default=str(icon))
            except tk.TclError:
                pass

        self._vars()
        self.palette = theme.apply(root, self.s.theme)
        self._build()
        self._apply_widget_colors()
        self._load_providers(self.s.providers)
        self._fit_window(self.s.geometry or "")
        root.protocol("WM_DELETE_WINDOW", self._close)
        root.after(100, self._drain)

    # ------------------------------------------------------------ variables

    def _vars(self):
        s = self.s
        self.v_folder = tk.StringVar(value=s.folder)
        self.v_recursive = tk.BooleanVar(value=s.recursive)
        self.v_tol = tk.IntVar(value=int(round(s.duration_tolerance)))
        self.v_album = tk.BooleanVar(value=s.require_album_match)
        self.v_uncensored = tk.BooleanVar(value=s.prefer_uncensored)
        self.v_threads = tk.IntVar(value=s.threads)
        self.v_remember = tk.IntVar(value=s.remember_days)
        self.v_lrc = tk.BooleanVar(value=s.write_lrc)
        self.v_elrc = tk.BooleanVar(value=s.write_elrc)
        self.v_txt = tk.StringVar(value=s.write_txt if s.write_txt in TXT_KEYS else "fallback")
        self.v_gaps = tk.BooleanVar(value=s.gap_lines)
        self.v_instr = tk.BooleanVar(value=s.write_instrumental)
        self.v_skip = tk.BooleanVar(value=s.skip_existing)
        self.v_overwrite = tk.BooleanVar(value=s.overwrite)
        self.v_where = tk.StringVar(value="folder" if s.output_dir else "next")
        self.v_outdir = tk.StringVar(value=s.output_dir)
        self.v_status = tk.StringVar()
        self.v_counts = tk.StringVar()
        self.v_note = tk.StringVar()

    # --------------------------------------------------------------- layout

    def _build(self):
        root = self.root
        root.title(t("app.title"))
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        top = ttk.Frame(root, padding=px(14, 10, 14, 4))
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text=t("top.folder")).grid(row=0, column=0, padx=px(0, 8))
        ttk.Entry(top, textvariable=self.v_folder).grid(row=0, column=1, sticky="ew")
        ttk.Button(top, text=t("top.browse"), command=self._browse, style="Bar.TButton").grid(row=0, column=2, padx=px(8))
        ttk.Checkbutton(top, text=t("top.subfolders"), variable=self.v_recursive,
                        style="Top.TCheckbutton").grid(row=0, column=3)
        ttk.Label(top, text=t("top.theme")).grid(row=0, column=4, padx=px(24, 6))
        self.cb_theme = self._combo(top, [t(f"theme.{k}") for k in THEME_KEYS],
                                    THEME_KEYS.index(self.s.theme) if self.s.theme in THEME_KEYS else 0,
                                    self._switch_theme, width=9)
        self.cb_theme.grid(row=0, column=5)
        ttk.Label(top, text=t("top.language")).grid(row=0, column=6, padx=px(16, 6))
        codes = [c for c, _ in LANGUAGES]
        self.cb_lang = self._combo(top, [name for _, name in LANGUAGES],
                                   codes.index(self.s.language) if self.s.language in codes else 0,
                                   self._switch_language, width=9)
        self.cb_lang.grid(row=0, column=7)

        body = ttk.Frame(root)
        body.grid(row=1, column=0, sticky="nsew", padx=px(14), pady=px(6))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        self.notebook = ttk.Notebook(body, width=px(LEFT_WIDTH))
        self.notebook.add(self._providers_tab(self.notebook), text=t("tab.providers"))
        self._canvases = []
        self.notebook.add(self._scrollable(self.notebook, self._files_tab), text=t("tab.files"))
        self.notebook.add(self._scrollable(self.notebook, self._matching_tab), text=t("tab.matching"))
        self.notebook.grid(row=0, column=0, sticky="ns")
        self._results(body).grid(row=0, column=1, sticky="nsew", padx=px(14, 0))

        bottom = ttk.Frame(root, padding=px(14, 4, 14, 10))
        bottom.grid(row=2, column=0, sticky="ew")
        bottom.columnconfigure(0, weight=1)
        self.progress = ttk.Progressbar(bottom, mode="determinate")
        self.progress.grid(row=0, column=0, sticky="ew", padx=px(0, 12))
        running = self.job is not None
        self.b_start = ttk.Button(bottom, text=t("btn.start"), command=self._start, style="Accent.TButton",
                                  state="disabled" if running else "normal")
        self.b_start.grid(row=0, column=1)
        self.b_stop = ttk.Button(bottom, text=t("btn.stop"), command=self._stop, style="Bar.TButton",
                                 state="normal" if running and not self.job.stop.is_set() else "disabled")
        self.b_stop.grid(row=0, column=2, padx=px(8, 0))
        info = ttk.Frame(bottom)
        info.grid(row=1, column=0, columnspan=3, sticky="ew", pady=px(6, 0))
        ttk.Label(info, textvariable=self.v_status, style="Status.TLabel").pack(side="left")
        ttk.Label(info, textvariable=self.v_counts, style="Status.TLabel").pack(side="right")
        self._show_state()

    @staticmethod
    def _combo(parent, values, index, on_change, width):
        cb = ttk.Combobox(parent, values=values, state="readonly", width=width)
        cb.current(index)
        cb.bind("<<ComboboxSelected>>", lambda e: on_change())
        return cb

    def _scrollable(self, parent, build):
        """A tab whose content scrolls when the window is too short for it."""
        outer = ttk.Frame(parent, style="Surface.TFrame")
        outer.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        canvas = tk.Canvas(outer, width=1, height=px(120), highlightthickness=0, borderwidth=0,
                           background=self.palette["surface"])
        canvas.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        inner = build(canvas)
        win = canvas.create_window(0, 0, window=inner, anchor="nw")
        self._canvases.append(canvas)

        def sync(_event=None):
            canvas.configure(scrollregion=(0, 0, inner.winfo_reqwidth(), inner.winfo_reqheight()))
            if inner.winfo_reqheight() > canvas.winfo_height() > 1:
                sb.grid(row=0, column=1, sticky="ns")
            else:
                sb.grid_remove()
                canvas.yview_moveto(0)

        def resize(event):
            canvas.itemconfigure(win, width=event.width)
            sync()

        def wheel(event):
            if sb.winfo_ismapped():
                canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1), "units")

        inner.bind("<Configure>", sync)
        canvas.bind("<Configure>", resize)
        outer.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
        outer.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        return outer

    def _providers_tab(self, parent):
        f = ttk.Frame(parent, padding=px(14), style="Surface.TFrame")
        f.columnconfigure(3, weight=1)
        f.rowconfigure(1, weight=1)

        self.ptree = ttk.Treeview(f, columns=("on", "name", "timing"), show="headings", height=5,
                                  selectmode="browse")
        for col, key, width, anchor in (("on", "col.on", 74, "center"), ("name", "col.provider", 104, "w"),
                                        ("timing", "col.best", 122, "w")):
            self.ptree.heading(col, text=t(key))
            self.ptree.column(col, width=px(width), minwidth=px(width), anchor=anchor, stretch=False)
        self.ptree.grid(row=1, column=0, sticky="nsw")
        psb = ttk.Scrollbar(f, orient="vertical", command=self.ptree.yview)
        psb.grid(row=1, column=1, sticky="ns")

        def pscroll(first, last):
            # Only show the scrollbar when some providers are hidden.
            if float(first) <= 0 and float(last) >= 1:
                psb.grid_remove()
            else:
                psb.grid()
            psb.set(first, last)

        self.ptree.configure(yscrollcommand=pscroll)
        self.ptree.bind("<Motion>", self._ptree_cursor)
        self.ptree.bind("<Button-1>", self._ptree_click)
        self.ptree.bind("<space>", lambda e: self._toggle_selected())
        self.ptree.bind("<<TreeviewSelect>>", self._show_note)

        side = ttk.Frame(f, style="Surface.TFrame")
        side.grid(row=1, column=2, sticky="n", padx=px(10, 0))
        side.columnconfigure(0, weight=1)
        ttk.Button(side, text=t("btn.up"), command=lambda: self._move(-1)).grid(row=0, column=0, sticky="ew", pady=px(0, 6))
        ttk.Button(side, text=t("btn.down"), command=lambda: self._move(1)).grid(row=1, column=0, sticky="ew", pady=px(0, 14))
        ttk.Button(side, text=t("btn.recommended"), command=self._reset_providers).grid(row=2, column=0, sticky="ew")

        self.v_note.set(t("providers.help"))
        ttk.Label(f, textvariable=self.v_note, style="Muted.TLabel", wraplength=px(440), justify="left").grid(
            row=2, column=0, columnspan=4, sticky="nw", pady=px(6, 6))

        ttk.Label(f, text=t("providers.mode"), style="Surface.TLabel").grid(row=3, column=0, columnspan=4, sticky="w")
        mode = MODE_KEYS.index(self.s.mode) if self.s.mode in MODE_KEYS else 0
        self.cb_mode = self._combo(f, [t(f"mode.{k}") for k in MODE_KEYS], mode, lambda: None, width=48)
        self.cb_mode.grid(row=4, column=0, columnspan=4, sticky="ew", pady=px(4, 0))
        return f

    def _files_tab(self, parent):
        f = ttk.Frame(parent, padding=px(14), style="Surface.TFrame")
        f.columnconfigure(0, weight=1)

        save = ttk.LabelFrame(f, text=t("files.save"), padding=px(10, 4, 10, 8))
        save.grid(row=0, column=0, sticky="ew")
        ttk.Checkbutton(save, text=t("files.lrc"), variable=self.v_lrc).pack(anchor="w")
        ttk.Checkbutton(save, text=t("files.elrc"), variable=self.v_elrc).pack(anchor="w")
        txt = ttk.Frame(save, style="Surface.TFrame")
        txt.pack(fill="x", pady=px(4, 2))
        txt.columnconfigure(1, weight=1)
        ttk.Label(txt, text=t("files.txt"), style="Surface.TLabel").grid(row=0, column=0, padx=px(0, 8))
        self.cb_txt = self._combo(txt, [t(f"txt.{k}") for k in TXT_KEYS], TXT_KEYS.index(self.v_txt.get()),
                                  lambda: self.v_txt.set(TXT_KEYS[max(0, self.cb_txt.current())]), width=10)
        self.cb_txt.grid(row=0, column=1, sticky="ew")
        ttk.Checkbutton(save, text=t("files.gaps"), variable=self.v_gaps).pack(anchor="w", pady=px(2, 0))
        ttk.Checkbutton(save, text=t("files.instrumental"), variable=self.v_instr).pack(anchor="w")

        ex = ttk.LabelFrame(f, text=t("files.existing"), padding=px(10, 4, 10, 8))
        ex.grid(row=1, column=0, sticky="ew", pady=px(10, 0))
        ttk.Checkbutton(ex, text=t("files.skip"), variable=self.v_skip).pack(anchor="w")
        ttk.Checkbutton(ex, text=t("files.overwrite"), variable=self.v_overwrite).pack(anchor="w")

        loc = ttk.LabelFrame(f, text=t("files.where"), padding=px(10, 4, 10, 10))
        loc.grid(row=2, column=0, sticky="ew", pady=px(10, 0))
        loc.columnconfigure(0, weight=1)
        ttk.Radiobutton(loc, text=t("where.next"), value="next", variable=self.v_where).grid(
            row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(loc, text=t("where.folder"), value="folder", variable=self.v_where).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=px(0, 4))
        ttk.Entry(loc, textvariable=self.v_outdir).grid(row=2, column=0, sticky="ew")
        ttk.Button(loc, text=t("top.browse"), command=self._browse_out).grid(row=2, column=1, padx=px(8, 0))
        return f

    def _matching_tab(self, parent):
        f = ttk.Frame(parent, padding=px(14), style="Surface.TFrame")
        f.columnconfigure(1, weight=1)
        r = 0

        def row(label, widget, hint=""):
            nonlocal r
            ttk.Label(f, text=label, style="Surface.TLabel").grid(row=r, column=0, sticky="w", pady=px(4))
            widget.grid(row=r, column=1, sticky="w", padx=px(10, 0), pady=px(4))
            r += 1
            if hint:
                ttk.Label(f, text=hint, style="Muted.TLabel", wraplength=px(420), justify="left").grid(
                    row=r, column=0, columnspan=2, sticky="w", pady=px(0, 6))
                r += 1

        row(t("match.tolerance"), ttk.Spinbox(f, from_=1, to=15, increment=1, width=6, textvariable=self.v_tol),
            t("match.tolerance_hint"))
        ttk.Checkbutton(f, text=t("match.album"), variable=self.v_album).grid(row=r, column=0, columnspan=2, sticky="w", pady=px(4))
        r += 1
        ttk.Checkbutton(f, text=t("match.uncensored"), variable=self.v_uncensored).grid(
            row=r, column=0, columnspan=2, sticky="w", pady=px(4))
        r += 1
        row(t("match.threads"), ttk.Spinbox(f, from_=1, to=8, increment=1, width=6, textvariable=self.v_threads))
        row(t("match.remember"), ttk.Spinbox(f, from_=0, to=90, increment=1, width=6, textvariable=self.v_remember),
            t("match.remember_hint"))
        ttk.Button(f, text=t("match.forget"), command=self._forget_missed).grid(row=r, column=0, sticky="w", pady=px(4, 0))
        return f

    def _results(self, parent):
        f = ttk.Frame(parent)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=3)
        f.rowconfigure(3, weight=1)

        bar = ttk.Frame(f)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=px(0, 6))
        ttk.Label(bar, text=t("results.show")).pack(side="left")
        keys = [k for k, _ in FILTERS]
        self.cb_filter = self._combo(bar, [t(f"filter.{k}") for k in keys], keys.index(self.filter_key),
                                     self._change_filter, width=14)
        self.cb_filter.pack(side="left", padx=px(6, 12))

        # Fixed columns are as wide as their longest possible text; song and details share the rest.
        body = tkfont.nametofont("TkDefaultFont")
        head = tkfont.Font(family=body.actual("family"), size=10, weight="bold")
        def fit(label, values):
            return max([head.measure(t(label))] + [body.measure(v) for v in values]) + px(26)
        statuses = ("saved", "instrumental", "not found", "skipped", "error")
        cols = (
            ("file", "col.song", px(220), False),
            ("result", "col.result", fit("col.result", [t(f"status.{k}") for k in statuses]), False),
            ("provider", "col.provider", fit("col.provider", [p.name for p in all_providers()]), False),
            ("timing", "col.timing", fit("col.timing", [t(f"sync.{k}") for k in ("word", "line", "plain")]), False),
            ("details", "col.details", px(160), False),
            ("folder", "col.folder", px(200), True),
        )
        self.rtree = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", height=5)
        for key, label, width, stretch in cols:
            self.rtree.heading(key, text=t(label))
            self.rtree.column(key, width=width, minwidth=px(40), stretch=stretch)
        self.rtree.grid(row=1, column=0, sticky="nsew")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.rtree.yview)
        sb.grid(row=1, column=1, sticky="ns")
        hsb = ttk.Scrollbar(f, orient="horizontal", command=self.rtree.xview)
        hsb.grid(row=2, column=0, sticky="ew")
        self.rtree.configure(yscrollcommand=sb.set, xscrollcommand=hsb.set)
        self.rtree.bind("<Double-1>", self._open_row)
        self.rtree.bind("<Motion>", self._hover_cell)
        self.rtree.bind("<Leave>", lambda e: self._hide_tip())
        self._tip = None
        self._tip_cell = None
        self.log = tk.Text(f, height=3, wrap="word", state="disabled", relief="flat", borderwidth=0,
                           font="TkDefaultFont", padx=px(8), pady=px(6), highlightthickness=1)
        self.log.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=px(8, 0))
        return f

    # ------------------------------------------------------------ providers

    def _load_providers(self, items: list[ProviderSetting]):
        self.ptree.delete(*self.ptree.get_children())
        for i, item in enumerate(items):
            p = PROVIDERS[item.id]
            self.ptree.insert("", "end", iid=p.id, tags=("odd",) if i % 2 else (),
                              values=(CHECK if item.enabled else "", p.name, _sync_text(p.best_sync.name.lower())))

    def _provider_settings(self) -> list[ProviderSetting]:
        return [ProviderSetting(iid, bool(self.ptree.set(iid, "on"))) for iid in self.ptree.get_children()]

    def _ptree_click(self, event):
        region = self.ptree.identify_region(event.x, event.y)
        if region == "separator":
            return "break"  # the columns have a fixed width
        if region != "cell":
            return
        iid = self.ptree.identify_row(event.y)
        if iid and self.ptree.identify_column(event.x) == "#1":
            self.ptree.set(iid, "on", "" if self.ptree.set(iid, "on") else CHECK)

    def _ptree_cursor(self, event):
        sep = self.ptree.identify_region(event.x, event.y) == "separator"
        self.ptree.configure(cursor="arrow" if sep else "")

    def _toggle_selected(self):
        for iid in self.ptree.selection():
            self.ptree.set(iid, "on", "" if self.ptree.set(iid, "on") else CHECK)

    def _show_note(self, _event=None):
        sel = self.ptree.selection()
        self.v_note.set(t(f"note.{sel[0]}") if sel else t("providers.help"))

    def _move(self, delta: int):
        sel = self.ptree.selection()
        if not sel:
            return
        iid = sel[0]
        idx = self.ptree.index(iid) + delta
        if 0 <= idx < len(self.ptree.get_children()):
            self.ptree.move(iid, "", idx)
            self.ptree.see(iid)
            for i, other in enumerate(self.ptree.get_children()):
                self.ptree.item(other, tags=("odd",) if i % 2 else ())

    def _reset_providers(self):
        self._load_providers([ProviderSetting(p.id, p.id in DEFAULT_ENABLED) for p in all_providers()])

    # -------------------------------------------------------- looks, language

    def _apply_widget_colors(self):
        p = self.palette
        self.log.configure(background=p["field"], foreground=p["text"], insertbackground=p["text"],
                           highlightbackground=p["border_strong"], highlightcolor=p["border_strong"])
        for tag, key in (("saved", "ok"), ("instrumental", "info"), ("error", "error"),
                         ("not found", "dim"), ("skipped", "dim")):
            self.rtree.tag_configure(tag, foreground=p[key])
        for tree in (self.rtree, self.ptree):
            tree.tag_configure("odd", background=p["stripe"])
        for canvas in self._canvases:
            canvas.configure(background=p["surface"])

    def _switch_theme(self):
        self.s.theme = THEME_KEYS[max(0, self.cb_theme.current())]
        self.palette = theme.apply(self.root, self.s.theme)
        self._apply_widget_colors()
        self._refilter()
        self._save()

    def _fit_window(self, saved: str | None = None):
        """The minimum height is what the content needs; the window never starts taller than the screen."""
        root = self.root
        root.update_idletasks()
        need = root.winfo_reqheight()
        root.minsize(px(980), need)
        if root.winfo_height() < need:
            root.geometry(f"{max(root.winfo_width(), px(980))}x{need}")
        if saved is None:
            return
        # Leave room for the title bar and the taskbar.
        max_w = root.winfo_screenwidth() - px(16)
        max_h = root.winfo_screenheight() - px(90)
        m = re.match(r"(\d+)x(\d+)([+-]-?\d+)?([+-]-?\d+)?$", saved or "")
        w, h = (int(m.group(1)), int(m.group(2))) if m else (px(1180), min(px(640), max_h))
        w, h = min(max(w, px(980)), max_w), min(max(h, need), max(max_h, need))
        x = int(m.group(3).lstrip("+")) if m and m.group(3) else None
        y = int(m.group(4).lstrip("+")) if m and m.group(4) else None
        if x is None or y is None:
            root.geometry(f"{w}x{h}")
            return
        x = min(max(x, 0), max(0, root.winfo_screenwidth() - w))
        y = min(max(y, 0), max(0, root.winfo_screenheight() - px(90) - h))
        root.geometry(f"{w}x{h}+{x}+{y}")

    def _switch_language(self):
        code = LANGUAGES[max(0, self.cb_lang.current())][0]
        if code == self.s.language:
            return
        providers = self._provider_settings()
        selected_tab = self.notebook.index("current")
        progress = (self.progress["value"], self.progress["maximum"])
        log_text = self.log.get("1.0", "end-1c")
        self._collect()
        self.s.language = code
        set_language(code)
        for child in self.root.winfo_children():
            child.destroy()
        self._build()
        self._apply_widget_colors()
        self._load_providers(providers)
        self._fit_window()
        self.notebook.select(selected_tab)
        self.progress.configure(value=progress[0], maximum=progress[1])
        if log_text:
            self._log(log_text)
        self._refilter()
        self._update_counts()
        self._save()

    def _show_state(self, key: str | None = None, **kw):
        if key is not None:
            self.state = (key, kw)
        key, kw = self.state
        self.v_status.set(t(key, **kw))

    def _save(self):
        try:
            self.s.save()
        except OSError:
            pass

    # ---------------------------------------------------------------- misc

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.v_folder.get() or None, title=t("dialog.music"))
        if d:
            self.v_folder.set(os.path.normpath(d))

    def _browse_out(self):
        d = filedialog.askdirectory(initialdir=self.v_outdir.get() or None, title=t("dialog.out"))
        if d:
            self.v_outdir.set(os.path.normpath(d))
            self.v_where.set("folder")

    def _forget_missed(self):
        NotFoundMemory(0).clear()
        self._log(t("log.forgot"))

    def _log(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _collect(self) -> Settings:
        s = self.s
        s.folder = self.v_folder.get().strip()
        s.recursive = self.v_recursive.get()
        s.providers = self._provider_settings()
        s.mode = MODE_KEYS[max(0, self.cb_mode.current())]
        try:
            s.duration_tolerance = max(0.5, float(self.v_tol.get()))
        except (tk.TclError, ValueError):
            s.duration_tolerance = 3.0
        s.require_album_match = self.v_album.get()
        s.prefer_uncensored = self.v_uncensored.get()
        try:
            s.threads = max(1, min(8, int(self.v_threads.get())))
        except (tk.TclError, ValueError):
            s.threads = 3
        try:
            s.remember_days = max(0, int(self.v_remember.get()))
        except (tk.TclError, ValueError):
            s.remember_days = 7
        s.write_lrc = self.v_lrc.get()
        s.write_elrc = self.v_elrc.get()
        s.write_txt = self.v_txt.get()
        s.gap_lines = self.v_gaps.get()
        s.write_instrumental = self.v_instr.get()
        s.skip_existing = self.v_skip.get()
        s.overwrite = self.v_overwrite.get()
        s.output_dir = self.v_outdir.get().strip() if self.v_where.get() == "folder" else ""
        s.geometry = self.root.geometry()
        return s

    # ----------------------------------------------------------------- run

    def _start(self):
        s = self._collect()
        if not s.folder or not Path(s.folder).exists():
            messagebox.showwarning(APP_NAME, t("warn.folder"))
            return
        if not any(p.enabled for p in s.providers):
            messagebox.showwarning(APP_NAME, t("warn.provider"))
            return
        if not (s.write_lrc or s.write_elrc or s.write_txt != "never"):
            messagebox.showwarning(APP_NAME, t("warn.format"))
            return
        if self.v_where.get() == "folder" and not s.output_dir:
            messagebox.showwarning(APP_NAME, t("warn.outdir"))
            return
        self._save()
        self.rtree.delete(*self.rtree.get_children())
        self.rows.clear()
        self.counts = {}
        self._update_counts()
        self.progress.configure(value=0, maximum=1)
        self.b_start.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self._show_state("state.working")

        q = self.events
        self.job = Job(s, on_event=lambda ev: q.put(("event", ev)),
                       on_progress=lambda d, total: q.put(("progress", (d, total))),
                       on_log=lambda m: q.put(("log", m)))

        def run():
            try:
                counts = self.job.run()
                q.put(("done", counts))
            except Exception as e:  # keep the window usable whatever happens
                q.put(("log", t("log.crashed", error=f"{e.__class__.__name__}: {e}")))
                q.put(("done", None))

        threading.Thread(target=run, daemon=True).start()

    def _stop(self):
        if self.job:
            self.job.stop.set()
            self._show_state("state.stopping")
            self.b_stop.configure(state="disabled")

    def _drain(self):
        try:
            for _ in range(500):
                kind, data = self.events.get_nowait()
                if kind == "event":
                    self._add_row(data)
                elif kind == "progress":
                    done, total = data
                    self.progress.configure(maximum=max(total, 1), value=done)
                    if not (self.job and self.job.stop.is_set()):
                        self._show_state("state.progress", done=done, total=total)
                elif kind == "log":
                    self._log(data)
                elif kind == "done":
                    self._finished(data)
        except queue.Empty:
            pass
        self.root.after(100, self._drain)

    def _add_row(self, ev: Event):
        folder = self.v_folder.get()
        try:
            shown = str(ev.path.parent.relative_to(folder))
        except ValueError:
            shown = str(ev.path.parent)
        if shown == ".":
            shown = ""
        iid = str(len(self.rows))
        self.rows[iid] = (ev, shown)
        self.counts[ev.status] = self.counts.get(ev.status, 0) + 1
        self._update_counts()
        if self._visible(ev):
            self._insert(iid)

    def _insert(self, iid: str):
        ev, shown = self.rows[iid]
        stripe = ("odd",) if len(self.rtree.get_children()) % 2 else ()
        self.rtree.insert("", "end", iid=iid, tags=(ev.status, *stripe),
                          values=(ev.path.name, t(f"status.{ev.status}"), ev.provider, _sync_text(ev.sync), ev.detail,
                                  shown))

    def _visible(self, ev: Event) -> bool:
        wanted = dict(FILTERS)[self.filter_key]
        return wanted is None or ev.status in wanted

    def _change_filter(self):
        self.filter_key = FILTERS[max(0, self.cb_filter.current())][0]
        self._refilter()

    def _refilter(self):
        self._hide_tip()
        self.rtree.delete(*self.rtree.get_children())
        for iid, (ev, _) in self.rows.items():
            if self._visible(ev):
                self._insert(iid)

    def _update_counts(self):
        c = self.counts
        self.v_counts.set(t("results.counts", saved=c.get("saved", 0) + c.get("instrumental", 0),
                            not_found=c.get("not found", 0), skipped=c.get("skipped", 0),
                            errors=c.get("error", 0)))

    def _finished(self, counts):
        self.b_start.configure(state="normal")
        self.b_stop.configure(state="disabled")
        stopped = self.job is not None and self.job.stop.is_set()
        self.job = None
        if counts is None:
            self._show_state("state.crashed")
            return
        saved = counts.get("saved", 0) + counts.get("instrumental", 0)
        self._show_state("state.stopped" if stopped else "state.done", saved=saved,
                         not_found=counts.get("not found", 0))

    def _hover_cell(self, event):
        """Shows the whole text of a cell that does not fit its column."""
        row = self.rtree.identify_row(event.y)
        col = self.rtree.identify_column(event.x)
        cell = (row, col)
        if cell == self._tip_cell:
            return
        self._hide_tip()
        self._tip_cell = cell
        if not row or not col:
            return
        text = str(self.rtree.set(row, col))
        width = self.rtree.column(col, "width")
        if not text or tkfont.nametofont("TkDefaultFont").measure(text) <= width - px(8):
            return
        tip = tk.Toplevel(self.root)
        tip.wm_overrideredirect(True)
        tk.Label(tip, text=text, justify="left", wraplength=px(560), padx=px(8), pady=px(4),
                 background=self.palette["surface"], foreground=self.palette["text"],
                 highlightthickness=1, highlightbackground=self.palette["border_strong"],
                 font="TkDefaultFont").pack()
        tip.update_idletasks()
        # Keep it inside the window, so it never runs off the right edge.
        right = self.root.winfo_rootx() + self.root.winfo_width()
        x = max(self.root.winfo_rootx(), min(event.x_root + px(14), right - tip.winfo_reqwidth() - px(4)))
        tip.wm_geometry(f"+{x}+{event.y_root + px(18)}")
        self._tip = tip

    def _hide_tip(self):
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None
        self._tip_cell = None

    def _open_row(self, _event):
        sel = self.rtree.selection()
        if not sel:
            return
        path = self.rows[sel[0]][0].path
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(path)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path.parent)])
        except OSError:
            pass

    def _close(self):
        if self.job:
            self.job.stop.set()
        self._collect()
        self._save()
        self.root.destroy()


def main() -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0
