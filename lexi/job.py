"""One run over a folder: scan, look up, write. Reports progress through callbacks."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from . import library, writer
from .engine import Engine
from .i18n import t
from .memory import NotFoundMemory
from .providers import Options, all_providers
from .settings import Settings


@dataclass
class Event:
    path: Path
    status: str  # "saved", "not found", "skipped", "error", "instrumental"
    detail: str = ""
    provider: str = ""
    sync: str = ""  # "word", "line" or "plain"


def build_engine(s: Settings, log=None) -> Engine:
    by_id = {p.id: p for p in all_providers()}
    chosen = [by_id[p.id] for p in s.providers if p.enabled and p.id in by_id]
    opts = Options(duration_tolerance=float(s.duration_tolerance),
                   require_album_match=s.require_album_match,
                   want_words=s.write_elrc)
    return Engine(chosen, s.mode, opts, s.prefer_uncensored, log=log)


def write_options(s: Settings) -> writer.WriteOptions:
    return writer.WriteOptions(lrc=s.write_lrc, elrc=s.write_elrc, txt=s.write_txt,
                               instrumental=s.write_instrumental, gap_lines=s.gap_lines,
                               overwrite=s.overwrite, output_dir=s.output_dir)


class Job:
    def __init__(self, settings: Settings, on_event, on_progress, on_log, retry_missed: bool = False):
        self.s = settings
        self.on_event = on_event
        self.on_progress = on_progress
        self.on_log = on_log
        self.retry_missed = retry_missed
        self.stop = threading.Event()

    def run(self) -> dict[str, int]:
        s = self.s
        root = Path(s.folder)
        counts = {"saved": 0, "instrumental": 0, "not found": 0, "skipped": 0, "error": 0}
        if not root.exists():
            self.on_log(t("log.folder_missing", path=root))
            return counts
        engine = build_engine(s, log=self.on_log)
        if not engine.providers:
            self.on_log(t("log.no_providers"))
            return counts
        wopts = write_options(s)
        memory = NotFoundMemory(s.remember_days)
        scan_root = root if root.is_dir() else root.parent

        self.on_log(t("log.scanning"))
        files = list(library.scan(root, s.recursive))
        total = len(files)
        self.on_log(t("log.found", count=total))
        done = 0
        self.on_progress(done, total)

        todo = []
        for path in files:
            if self.stop.is_set():
                break
            base = writer.target_base(path, scan_root, wopts)
            if s.skip_existing and not s.overwrite and writer.existing(base):
                counts["skipped"] += 1
                done += 1
                self.on_event(Event(path, "skipped", t("detail.has_lyrics")))
                continue
            if not self.retry_missed and memory.recently_missed(path):
                counts["skipped"] += 1
                done += 1
                self.on_event(Event(path, "skipped", t("detail.recent_miss", days=s.remember_days)))
                continue
            todo.append((path, base))
        self.on_progress(done, total)

        def work(item):
            path, base = item
            if self.stop.is_set():
                return Event(path, "skipped", t("detail.stopped"))
            try:
                track = library.read_track(path)
            except Exception as e:
                return Event(path, "error", t("detail.tags", error=e))
            if not track.title:
                return Event(path, "error", t("detail.no_title"))
            result = engine.find(track)
            if not result.found:
                if not result.errors:
                    memory.mark(path)
                    return Event(path, "not found")
                detail = "; ".join(result.errors[:3])
                every_provider_failed = len(result.errors) >= len(engine.providers)
                return Event(path, "error" if every_provider_failed else "not found", detail)
            files_to_write = writer.plan(result.lyrics, wopts)
            if result.lyrics.instrumental and not files_to_write:
                memory.mark(path)
                return Event(path, "instrumental", t("detail.nothing_written"), result.provider)
            try:
                written = writer.write(base, files_to_write, wopts.overwrite)
            except OSError as e:
                return Event(path, "error", t("detail.write", error=e))
            memory.forget(path)
            exts = ", ".join(p.suffix for p in written) or t("detail.nothing_new")
            status = "instrumental" if result.lyrics.instrumental else "saved"
            sync = "" if result.lyrics.instrumental else result.lyrics.sync.name.lower()
            return Event(path, status, exts, result.provider, sync)

        threads = max(1, min(int(s.threads), 8))
        try:
            with ThreadPoolExecutor(max_workers=threads) as pool:
                futures = [pool.submit(work, item) for item in todo]
                for fut in as_completed(futures):
                    if fut.cancelled():
                        continue
                    ev = fut.result()
                    counts[ev.status] = counts.get(ev.status, 0) + 1
                    done += 1
                    self.on_event(ev)
                    self.on_progress(done, total)
                    if self.stop.is_set():
                        for f in futures:
                            f.cancel()
        finally:
            memory.save()
        return counts
