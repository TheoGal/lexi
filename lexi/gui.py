"""The Lexi window."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, __version__, theme
from .engine import MODES
from .job import Event, Job
from .memory import NotFoundMemory
from .providers import DEFAULT_ENABLED, all_providers
from .settings import ProviderSetting, Settings

PROVIDERS = {p.id: p for p in all_providers()}
TXT_CHOICES = [("never", "Never"), ("fallback", "Only when no timed lyrics exist"), ("always", "Always")]
LEFT_WIDTH = 470
PROVIDER_COLUMNS = (("on", "On", 40, "center"), ("name", "Provider", 122, "w"), ("timing", "Best timing", 124, "w"))
FILTERS = ["All", "Saved", "Not found", "Skipped", "Errors"]
STATUS_FILTER = {"Saved": {"saved", "instrumental"}, "Not found": {"not found"},
                 "Skipped": {"skipped"}, "Errors": {"error"}}


def _resource(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / name


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.s = Settings.load()
        self.events: queue.Queue = queue.Queue()
        self.job: Job | None = None
        self.rows: dict[str, tuple[Event, str]] = {}
        self.counts: dict[str, int] = {}

        root.title(f"{APP_NAME} - lyrics downloader")
        root.minsize(1040, 700)
        if self.s.geometry:
            try:
                root.geometry(self.s.geometry)
            except tk.TclError:
                pass
        else:
            root.geometry("1200x760")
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
        root.protocol("WM_DELETE_WINDOW", self._close)
        root.after(100, self._drain)

    # ------------------------------------------------------------ variables

    def _vars(self):
        s = self.s
        self.v_folder = tk.StringVar(value=s.folder)
        self.v_recursive = tk.BooleanVar(value=s.recursive)
        self.v_mode = tk.StringVar(value=MODES.get(s.mode, MODES["priority"]))
        self.v_tol = tk.IntVar(value=int(round(s.duration_tolerance)))
        self.v_album = tk.BooleanVar(value=s.require_album_match)
        self.v_uncensored = tk.BooleanVar(value=s.prefer_uncensored)
        self.v_threads = tk.IntVar(value=s.threads)
        self.v_remember = tk.IntVar(value=s.remember_days)
        self.v_lrc = tk.BooleanVar(value=s.write_lrc)
        self.v_elrc = tk.BooleanVar(value=s.write_elrc)
        self.v_txt = tk.StringVar(value=s.write_txt)
        self.v_gaps = tk.BooleanVar(value=s.gap_lines)
        self.v_instr = tk.BooleanVar(value=s.write_instrumental)
        self.v_skip = tk.BooleanVar(value=s.skip_existing)
        self.v_overwrite = tk.BooleanVar(value=s.overwrite)
        self.v_where = tk.StringVar(value="folder" if s.output_dir else "next")
        self.v_outdir = tk.StringVar(value=s.output_dir)
        self.v_filter = tk.StringVar(value="All")
        self.v_status = tk.StringVar(value="Pick a music folder and press Start.")
        self.v_theme = tk.StringVar(value="Dark" if s.theme == "dark" else "Light")

    # --------------------------------------------------------------- layout

    def _build(self):
        root = self.root
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        top = ttk.Frame(root, padding=(14, 12, 14, 6))
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Music folder").grid(row=0, column=0, padx=(0, 8))
        ttk.Entry(top, textvariable=self.v_folder).grid(row=0, column=1, sticky="ew")
        ttk.Button(top, text="Browse...", command=self._browse, style="Bar.TButton").grid(row=0, column=2, padx=8)
        ttk.Checkbutton(top, text="Include subfolders", variable=self.v_recursive,
                        style="Top.TCheckbutton").grid(row=0, column=3)
        ttk.Label(top, text="Theme").grid(row=0, column=4, padx=(24, 6))
        cb = ttk.Combobox(top, textvariable=self.v_theme, values=["Light", "Dark"], state="readonly", width=7)
        cb.grid(row=0, column=5)
        cb.bind("<<ComboboxSelected>>", lambda e: self._switch_theme())

        body = ttk.Frame(root)
        body.grid(row=1, column=0, sticky="nsew", padx=14, pady=6)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        left = ttk.Notebook(body, width=LEFT_WIDTH)
        left.add(self._providers_tab(left), text="Providers")
        left.add(self._files_tab(left), text="Files")
        left.add(self._matching_tab(left), text="Matching")
        left.grid(row=0, column=0, sticky="ns")
        self._results(body).grid(row=0, column=1, sticky="nsew", padx=(14, 0))

        bottom = ttk.Frame(root, padding=(14, 6, 14, 12))
        bottom.grid(row=2, column=0, sticky="ew")
        bottom.columnconfigure(0, weight=1)
        self.progress = ttk.Progressbar(bottom, mode="determinate")
        self.progress.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.b_start = ttk.Button(bottom, text="Start", command=self._start, style="Accent.TButton")
        self.b_start.grid(row=0, column=1)
        self.b_stop = ttk.Button(bottom, text="Stop", command=self._stop, state="disabled", style="Bar.TButton")
        self.b_stop.grid(row=0, column=2, padx=(8, 0))
        ttk.Label(bottom, textvariable=self.v_status, style="Status.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

    def _providers_tab(self, parent):
        f = ttk.Frame(parent, padding=14, style="Surface.TFrame")
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        ttk.Label(f, text="Click a row's first column to switch it on or off.\nThe order decides who is asked first. Recommended\nputs the widest coverage first.",
                  justify="left", style="Muted.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        self.ptree = ttk.Treeview(f, columns=("on", "name", "timing"), show="headings", height=11,
                                  selectmode="browse")
        for col, text, width, anchor in PROVIDER_COLUMNS:
            self.ptree.heading(col, text=text)
            self.ptree.column(col, width=width, minwidth=width, anchor=anchor, stretch=False)
        self.ptree.grid(row=1, column=0, sticky="nsw")
        self.ptree.bind("<Motion>", self._ptree_cursor)
        self.ptree.bind("<Button-1>", self._ptree_click)
        self.ptree.bind("<space>", lambda e: self._toggle_selected())
        self.ptree.bind("<<TreeviewSelect>>", self._show_note)

        side = ttk.Frame(f, style="Surface.TFrame")
        side.grid(row=1, column=1, sticky="n", padx=(10, 0))
        side.columnconfigure(0, weight=1)
        ttk.Button(side, text="Up", command=lambda: self._move(-1)).grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Button(side, text="Down", command=lambda: self._move(1)).grid(row=1, column=0, sticky="ew", pady=(0, 14))
        ttk.Button(side, text="Recommended", command=self._reset_providers).grid(row=2, column=0, sticky="ew")

        self.v_note = tk.StringVar(value="")
        ttk.Label(f, textvariable=self.v_note, style="Muted.TLabel", wraplength=420, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(6, 10))

        ttk.Label(f, text="Mode", style="Surface.TLabel").grid(row=3, column=0, columnspan=2, sticky="w")
        ttk.Combobox(f, textvariable=self.v_mode, values=list(MODES.values()), state="readonly", width=48).grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        return f

    def _files_tab(self, parent):
        f = ttk.Frame(parent, padding=14, style="Surface.TFrame")
        f.columnconfigure(0, weight=1)

        save = ttk.LabelFrame(f, text="Save these files", padding=(10, 4, 10, 8))
        save.grid(row=0, column=0, sticky="ew")
        ttk.Checkbutton(save, text=".lrc  - line-by-line (Plex and most players)", variable=self.v_lrc).pack(anchor="w")
        ttk.Checkbutton(save, text=".elrc - word-by-word, when available (Navidrome)",
                        variable=self.v_elrc).pack(anchor="w")
        ttk.Label(save, text="Plain .txt", style="Surface.TLabel").pack(anchor="w", pady=(6, 0))
        for value, text in TXT_CHOICES:
            ttk.Radiobutton(save, text=text, value=value, variable=self.v_txt).pack(anchor="w", padx=(12, 0))
        ttk.Checkbutton(save, text="Add an empty line during long instrumental breaks",
                        variable=self.v_gaps).pack(anchor="w", pady=(6, 0))
        ttk.Checkbutton(save, text='Write "Instrumental" .txt for instrumental tracks',
                        variable=self.v_instr).pack(anchor="w")

        ex = ttk.LabelFrame(f, text="Songs that already have lyrics", padding=(10, 4, 10, 8))
        ex.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        ttk.Checkbutton(ex, text="Skip them", variable=self.v_skip).pack(anchor="w")
        ttk.Checkbutton(ex, text="Overwrite their files", variable=self.v_overwrite).pack(anchor="w")

        loc = ttk.LabelFrame(f, text="Where", padding=(10, 4, 10, 10))
        loc.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        loc.columnconfigure(0, weight=1)
        ttk.Radiobutton(loc, text="Next to each song", value="next", variable=self.v_where).grid(
            row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(loc, text="In another folder (keeps the subfolders)", value="folder",
                        variable=self.v_where).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 4))
        ttk.Entry(loc, textvariable=self.v_outdir).grid(row=2, column=0, sticky="ew")
        ttk.Button(loc, text="Browse...", command=self._browse_out).grid(row=2, column=1, padx=(8, 0))
        return f

    def _matching_tab(self, parent):
        f = ttk.Frame(parent, padding=14, style="Surface.TFrame")
        f.columnconfigure(1, weight=1)
        r = 0

        def row(label, widget, hint=""):
            nonlocal r
            ttk.Label(f, text=label, style="Surface.TLabel").grid(row=r, column=0, sticky="w", pady=4)
            widget.grid(row=r, column=1, sticky="w", padx=(10, 0), pady=4)
            r += 1
            if hint:
                ttk.Label(f, text=hint, style="Muted.TLabel", wraplength=420, justify="left").grid(
                    row=r, column=0, columnspan=2, sticky="w", pady=(0, 6))
                r += 1

        row("Duration tolerance (seconds)", ttk.Spinbox(f, from_=1, to=15, increment=1, width=6, textvariable=self.v_tol),
            "How far a provider's song length may be from yours. Higher finds more, but less accurately.")
        ttk.Checkbutton(f, text="Album must match", variable=self.v_album).grid(row=r, column=0, columnspan=2, sticky="w", pady=4)
        r += 1
        ttk.Checkbutton(f, text="Prefer uncensored lyrics (Best sync level mode)", variable=self.v_uncensored).grid(
            row=r, column=0, columnspan=2, sticky="w", pady=4)
        r += 1
        row("Songs looked up at once", ttk.Spinbox(f, from_=1, to=8, increment=1, width=6, textvariable=self.v_threads))
        row("Remember songs without lyrics (days)",
            ttk.Spinbox(f, from_=0, to=90, increment=1, width=6, textvariable=self.v_remember),
            "Those songs are skipped on the next runs, to spare the providers. 0 asks again every time.")
        ttk.Button(f, text="Forget them now", command=self._forget_missed).grid(row=r, column=0, sticky="w", pady=(4, 0))
        return f

    def _results(self, parent):
        f = ttk.Frame(parent)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)

        bar = ttk.Frame(f)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(bar, text="Show").pack(side="left")
        cb = ttk.Combobox(bar, textvariable=self.v_filter, values=FILTERS, state="readonly", width=12)
        cb.pack(side="left", padx=(6, 12))
        cb.bind("<<ComboboxSelected>>", lambda e: self._refilter())
        self.v_counts = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.v_counts).pack(side="left")

        cols = (("file", "Song", 260), ("result", "Result", 90), ("provider", "Provider", 90),
                ("timing", "Timing", 105), ("details", "Details", 120))
        self.rtree = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings")
        for key, text, width in cols:
            self.rtree.heading(key, text=text)
            self.rtree.column(key, width=width, minwidth=60, stretch=key in ("file", "details"))
        self.rtree.grid(row=1, column=0, sticky="nsew")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.rtree.yview)
        sb.grid(row=1, column=1, sticky="ns")
        self.rtree.configure(yscrollcommand=sb.set)
        self.rtree.bind("<Double-1>", self._open_row)
        self.log = tk.Text(f, height=5, wrap="word", state="disabled", relief="flat", borderwidth=0,
                           font="TkDefaultFont", padx=8, pady=6, highlightthickness=1)
        self.log.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        return f

    # ------------------------------------------------------------ providers

    def _load_providers(self, items: list[ProviderSetting]):
        self.ptree.delete(*self.ptree.get_children())
        for i, item in enumerate(items):
            p = PROVIDERS[item.id]
            self.ptree.insert("", "end", iid=p.id, tags=("odd",) if i % 2 else (),
                              values=("\u2714" if item.enabled else "", p.name, p.best_sync.label))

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
            self.ptree.set(iid, "on", "" if self.ptree.set(iid, "on") else "\u2714")

    def _ptree_cursor(self, event):
        sep = self.ptree.identify_region(event.x, event.y) == "separator"
        self.ptree.configure(cursor="arrow" if sep else "")

    def _apply_widget_colors(self):
        p = self.palette
        self.log.configure(background=p["field"], foreground=p["text"], insertbackground=p["text"],
                           highlightbackground=p["border_strong"], highlightcolor=p["border_strong"])
        for tag, key in (("saved", "ok"), ("instrumental", "info"), ("error", "error"),
                         ("not found", "dim"), ("skipped", "dim")):
            self.rtree.tag_configure(tag, foreground=p[key])
        for tree in (self.rtree, self.ptree):
            tree.tag_configure("odd", background=p["stripe"])

    def _switch_theme(self):
        name = "dark" if self.v_theme.get() == "Dark" else "light"
        self.s.theme = name
        self.palette = theme.apply(self.root, name)
        self._apply_widget_colors()
        self._refilter()
        try:
            self.s.save()
        except OSError:
            pass

    def _toggle_selected(self):
        for iid in self.ptree.selection():
            self.ptree.set(iid, "on", "" if self.ptree.set(iid, "on") else "\u2714")

    def _show_note(self, _event=None):
        sel = self.ptree.selection()
        self.v_note.set(PROVIDERS[sel[0]].note if sel else "")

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

    # ---------------------------------------------------------------- misc

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.v_folder.get() or None, title="Music folder")
        if d:
            self.v_folder.set(os.path.normpath(d))

    def _browse_out(self):
        d = filedialog.askdirectory(initialdir=self.v_outdir.get() or None, title="Save lyrics in")
        if d:
            self.v_outdir.set(os.path.normpath(d))
            self.v_where.set("folder")

    def _forget_missed(self):
        NotFoundMemory(0).clear()
        self._log("Forgot the songs that had no lyrics; they will be looked up again.")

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
        s.mode = next((k for k, v in MODES.items() if v == self.v_mode.get()), "priority")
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
        s.theme = "dark" if self.v_theme.get() == "Dark" else "light"
        return s

    # ----------------------------------------------------------------- run

    def _start(self):
        s = self._collect()
        if not s.folder or not Path(s.folder).exists():
            messagebox.showwarning(APP_NAME, "Pick a music folder first.")
            return
        if not any(p.enabled for p in s.providers):
            messagebox.showwarning(APP_NAME, "Switch on at least one provider.")
            return
        if not (s.write_lrc or s.write_elrc or s.write_txt != "never"):
            messagebox.showwarning(APP_NAME, "Choose at least one kind of file to save.")
            return
        if self.v_where.get() == "folder" and not s.output_dir:
            messagebox.showwarning(APP_NAME, "Choose the folder to save lyrics in.")
            return
        try:
            s.save()
        except OSError:
            pass
        self.rtree.delete(*self.rtree.get_children())
        self.rows.clear()
        self.counts = {}
        self._update_counts()
        self.progress.configure(value=0, maximum=1)
        self.b_start.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self.v_status.set("Working...")

        q = self.events
        self.job = Job(s, on_event=lambda ev: q.put(("event", ev)),
                       on_progress=lambda d, t: q.put(("progress", (d, t))),
                       on_log=lambda m: q.put(("log", m)))

        def run():
            try:
                counts = self.job.run()
                q.put(("done", counts))
            except Exception as e:  # keep the window usable whatever happens
                q.put(("log", f"Stopped by an error: {e.__class__.__name__}: {e}"))
                q.put(("done", None))

        threading.Thread(target=run, daemon=True).start()

    def _stop(self):
        if self.job:
            self.job.stop.set()
            self.v_status.set("Stopping after the songs in progress...")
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
                    self.v_status.set(f"{done} of {total} songs")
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
            shown = str(ev.path.relative_to(folder))
        except ValueError:
            shown = ev.path.name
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
                          values=(shown, ev.status, ev.provider, ev.sync, ev.detail))

    def _visible(self, ev: Event) -> bool:
        wanted = STATUS_FILTER.get(self.v_filter.get())
        return wanted is None or ev.status in wanted

    def _refilter(self):
        self.rtree.delete(*self.rtree.get_children())
        for iid, (ev, _) in self.rows.items():
            if self._visible(ev):
                self._insert(iid)

    def _update_counts(self):
        c = self.counts
        saved = c.get("saved", 0) + c.get("instrumental", 0)
        self.v_counts.set(f"Saved {saved}   Not found {c.get('not found', 0)}   "
                          f"Skipped {c.get('skipped', 0)}   Errors {c.get('error', 0)}")

    def _finished(self, counts):
        self.b_start.configure(state="normal")
        self.b_stop.configure(state="disabled")
        stopped = self.job is not None and self.job.stop.is_set()
        self.job = None
        if counts is None:
            self.v_status.set("Stopped because of an error, see the log.")
            return
        saved = counts.get("saved", 0) + counts.get("instrumental", 0)
        self.v_status.set(("Stopped. " if stopped else "Done. ") +
                          f"Saved lyrics for {saved} songs, {counts.get('not found', 0)} not found.")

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
        try:
            self._collect().save()
        except OSError:
            pass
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
