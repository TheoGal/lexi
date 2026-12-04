"""Asks the providers for lyrics according to the chosen mode."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from . import http, lrc
from .i18n import t
from .model import Lyrics, Sync, TrackInfo
from .providers import Options, Provider

MODES = {
    "priority": "Priority (first provider that has lyrics wins)",
    "rotation": "Rotation (spread lookups over providers)",
    "best": "Best sync level (keep looking for word-by-word)",
}
DEFAULT_COOLDOWN = 60.0


@dataclass
class Result:
    lyrics: Lyrics | None = None
    provider: str = ""
    errors: list[str] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return self.lyrics is not None


class Engine:
    def __init__(self, providers: list[Provider], mode: str = "priority",
                 options: Options | None = None, prefer_uncensored: bool = False,
                 log=None):
        self.providers = providers
        self.mode = mode if mode in MODES else "priority"
        self.opts = options or Options()
        if self.mode == "best":
            self.opts.want_words = True
        self.prefer_uncensored = prefer_uncensored
        self.log = log or (lambda msg: None)
        self._lock = threading.Lock()
        self._cursor = 0
        self._cooldown: dict[str, float] = {}

    def _ordered(self) -> list[Provider]:
        if self.mode != "rotation" or not self.providers:
            return list(self.providers)
        with self._lock:
            start = self._cursor % len(self.providers)
            self._cursor = (start + 1) % len(self.providers)
        return self.providers[start:] + self.providers[:start]

    def _cooling(self, p: Provider) -> bool:
        with self._lock:
            until = self._cooldown.get(p.id)
            return until is not None and until > time.monotonic()

    def _ask(self, p: Provider, track: TrackInfo, result: Result) -> Lyrics | None:
        if self._cooling(p):
            return None
        try:
            lyrics = p.fetch(track, self.opts)
        except http.RateLimited as e:
            wait = e.retry_after if e.retry_after and e.retry_after > 0 else DEFAULT_COOLDOWN
            with self._lock:
                self._cooldown[p.id] = time.monotonic() + min(wait, 3600)
            self.log(t("log.rate_limited", name=p.name, seconds=f"{wait:.0f}"))
            result.errors.append(f"{p.name}: rate limited")
            return None
        except http.ProviderError as e:
            result.errors.append(f"{p.name}: {e}")
            return None
        except Exception as e:  # a provider changed its responses
            result.errors.append(f"{p.name}: {e.__class__.__name__}: {e}")
            return None
        if lyrics is None:
            return None
        lyrics = clean(lyrics)
        if lyrics.is_empty or is_placeholder(lyrics):
            return None
        return lyrics

    def find(self, track: TrackInfo) -> Result:
        result = Result()
        if self.mode != "best":
            for p in self._ordered():
                lyrics = self._ask(p, track, result)
                if lyrics is not None:
                    result.lyrics, result.provider = lyrics, p.name
                    return result
            return result

        best_rank = None
        for p in self._ordered():
            if best_rank is not None and (p.best_sync, False) >= best_rank:
                continue  # cannot beat what we already have
            lyrics = self._ask(p, track, result)
            if lyrics is None:
                continue
            if lyrics.instrumental:
                result.lyrics, result.provider = lyrics, p.name
                return result
            rank = (lyrics.sync, self.prefer_uncensored and lyrics.is_censored)
            if best_rank is None or rank < best_rank:
                best_rank = rank
                result.lyrics, result.provider = lyrics, p.name
            if rank == (Sync.WORD, False):
                break
        return result


def clean(lyrics: Lyrics) -> Lyrics:
    """Drop credit lines, a leading "Artist - Title" line and short blank gaps."""
    if lyrics.instrumental:
        return lyrics
    lines = [l for l in lyrics.lines if l.is_blank or not lrc.is_credit_line(l.text)]
    timed = [l for l in lines if l.start is not None and not l.is_blank]
    if timed and timed[0].start < lrc.TITLE_HEADER_MAX_SECS * 1000 and _is_title_header(timed[0].text):
        lines.remove(timed[0])
    if any(l.start is not None for l in lines):
        kept = []
        for i, l in enumerate(lines):
            if l.is_blank:
                nxt = next((x.start for x in lines[i + 1:] if x.start is not None), None)
                if l.start is None or (nxt is not None and nxt - l.start < lrc.BLANK_GAP_MIN_SECS * 1000):
                    continue
            kept.append(l)
        lines = kept
    while lines and lines[0].is_blank:
        lines.pop(0)
    return Lyrics(lines)


def is_placeholder(lyrics: Lyrics) -> bool:
    """A line like "纯音乐，请欣赏" (instrumental, enjoy) instead of lyrics: usually a wrong match."""
    if lyrics.instrumental:
        return False
    content = [l.text for l in lyrics.lines if not l.is_blank]
    if len(content) > lrc.MAX_INSTRUMENTAL_TIMED_LINES:
        return False
    text = " ".join(content).lower()
    return any(m in text for m in lrc.PLACEHOLDER_MARKERS)


def _is_title_header(text: str) -> bool:
    return (" - " in text or " \u2014 " in text) and any(c.isalpha() for c in text)
