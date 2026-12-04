from __future__ import annotations

from .. import http
from ..matching import albums_match, matches_duration
from ..model import Line, Lyrics, Sync, TrackInfo, Word
from . import Options, Provider

BASE_URL = "https://api.lrcmux.dev"
KNOWN_SOURCES = ["deezer", "genius", "kugou", "lrclib", "netease", "ytmusic"]


class Lrcmux(Provider):
    id = "lrcmux"
    name = "lrcmux"
    best_sync = Sync.WORD
    note = "Widest coverage: one request searches Genius, Deezer, KuGou, LRCLIB, NetEase and YouTube Music"

    def __init__(self, base_url: str = BASE_URL, sources: list[str] | None = None):
        self.base_url = base_url.rstrip("/")
        picked = [s for s in (sources or KNOWN_SOURCES) if s in KNOWN_SOURCES]
        self.sources = ",".join(dict.fromkeys(picked)) or ",".join(KNOWN_SOURCES)

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        if not track.has_artist:
            return None
        resp = http.get(f"{self.base_url}/get", params={
            "artist": track.first_artist,
            "title": track.title,
            "album": track.album,
            "duration": str(int(track.duration)),
            "sources": self.sources,
        })
        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "lrcmux")
        data = http.json_of(resp, "lrcmux")
        meta = data.get("meta") or {}
        source = (meta.get("source") or {}).get("id", "")
        if source not in KNOWN_SOURCES or source not in self.sources.split(","):
            raise http.ProviderError("lrcmux answered from a source that was not requested")
        info = data.get("track") or {}
        if not matches_duration(track, info.get("duration") or 0, opts.duration_tolerance):
            return None
        if opts.require_album_match and not albums_match(track.album, info.get("album") or ""):
            return None
        if meta.get("instrumental"):
            return Lyrics(instrumental=True)

        level = meta.get("level")
        raw_lines = data.get("lines") or []
        lines = []
        for raw in raw_lines:
            text = raw.get("text") or ""
            start = raw.get("start") if level in ("word", "line") else None
            end = raw.get("end")
            words = []
            if level == "word" and raw.get("words"):
                ws = raw["words"]
                for i, w in enumerate(ws):
                    w_end = w.get("end")
                    if w_end is None:
                        w_end = ws[i + 1]["start"] if i + 1 < len(ws) else (end if end is not None else w["start"])
                    words.append(Word(w.get("text", ""), int(w["start"]), int(w_end)))
            if level in ("word", "line") and start is None:
                continue
            lines.append(Line(text.strip(), start, end, words))
        lyrics = Lyrics(lines)
        return None if lyrics.is_empty else lyrics
