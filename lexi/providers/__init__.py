"""Lyrics providers. Each one mirrors a provider of the Navidrome lyrics plugin."""

from __future__ import annotations

from dataclasses import dataclass

from ..model import Lyrics, Sync, TrackInfo


@dataclass
class Options:
    duration_tolerance: float = 3.0  # seconds
    require_album_match: bool = False
    want_words: bool = False  # prefer word-by-word lyrics when a provider offers both


class Provider:
    id: str = ""
    name: str = ""
    best_sync: Sync = Sync.PLAIN  # best timing this provider can return
    note: str = ""

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        """Lyrics for the track, None when not found. Raises ProviderError."""
        raise NotImplementedError


def all_providers() -> list[Provider]:
    from . import (binilyrics, genie, kugou, lrclib, lrcmux, lrcred, lyricsovh, netease,
                   qqmusic, stixoi, unison)

    # Recommended order: widest coverage first, niche catalogs last.
    return [
        lrcmux.Lrcmux(),
        lrclib.Lrclib(),
        netease.NetEase(),
        kugou.KuGou(),
        qqmusic.QQMusic(),
        unison.Unison(),
        lrcred.LrcRed(),
        binilyrics.BiniLyrics(),
        lyricsovh.LyricsOvh(),
        stixoi.Stixoi(),
        genie.Genie(),
    ]


DEFAULT_ENABLED = {"lrcmux", "lrclib", "netease", "kugou", "qqmusic", "unison", "lrc.red",
                   "binilyrics", "lyrics.ovh", "stixoi"}
