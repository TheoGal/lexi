from __future__ import annotations

import re

from .. import http, lrc
from ..matching import albums_match, matches_duration
from ..model import Line, Lyrics, Sync, TrackInfo, Word
from . import Options, Provider

SEARCH_URL = "https://music.163.com/api/search/get"
LYRICS_URL = "https://music.163.com/api/song/lyric/v1"
HEADERS = {"Referer": "https://music.163.com"}

_YRC_LINE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
_YRC_WORD = re.compile(r"\((\d+),(\d+),-?\d+\)([^(]*)")


class NetEase(Provider):
    id = "netease"
    name = "NetEase"
    best_sync = Sync.WORD
    note = "Huge streaming catalog, Chinese and a lot of Western pop, often word-by-word"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        if not track.has_artist:
            return None
        resp = http.get(SEARCH_URL, browser=True, headers=HEADERS, params={
            "s": f"{track.first_artist} {track.title}", "type": "1", "limit": "20", "offset": "0",
        })
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "NetEase search")
        songs = ((http.json_of(resp, "NetEase search") or {}).get("result") or {}).get("songs") or []
        song = next(
            (s for s in songs
             if s.get("duration") is not None
             and matches_duration(track, s["duration"] / 1000, opts.duration_tolerance)
             and (not opts.require_album_match or albums_match(track.album, (s.get("album") or {}).get("name") or ""))),
            None,
        )
        if song is None:
            return None

        resp = http.get(LYRICS_URL, browser=True, headers=HEADERS, params={
            "id": str(song["id"]), "lv": "-1", "kv": "-1", "tv": "-1", "yv": "1",
        })
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "NetEase lyrics")
        data = http.json_of(resp, "NetEase lyrics") or {}
        if data.get("pureMusic"):
            return Lyrics(instrumental=True)

        yrc = _text(data.get("yrc"))
        line_lrc = _text(data.get("lrc"))
        order = ["word", "line"] if opts.want_words else ["line", "word"]
        for kind in order:
            if kind == "word" and yrc:
                lyrics = parse_yrc(yrc)
                if not lyrics.is_empty:
                    return lyrics
            if kind == "line" and line_lrc and lrc.is_synced(line_lrc):
                lyrics = lrc.parse(_strip_metadata(line_lrc))
                if not lyrics.is_empty:
                    return lyrics
        if line_lrc and not lrc.is_synced(line_lrc):
            lyrics = Lyrics.plain(_strip_metadata(line_lrc))
            return None if lyrics.is_empty else lyrics
        return None


def _text(content) -> str | None:
    if not isinstance(content, dict):
        return None
    t = content.get("lyric")
    return t.strip() if isinstance(t, str) and t.strip() else None


def _strip_metadata(text: str) -> str:
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("{"))


def parse_yrc(yrc: str) -> Lyrics:
    """YRC: [lineStart,lineDur](wordStart,wordDur,0)word... with absolute ms."""
    lines = []
    for raw in yrc.splitlines():
        m = _YRC_LINE.match(raw.strip())
        if not m:
            continue
        start, dur = int(m.group(1)), int(m.group(2))
        words = [Word(w.group(3), int(w.group(1)), int(w.group(1)) + int(w.group(2)))
                 for w in _YRC_WORD.finditer(m.group(3))]
        words = [w for w in words if w.text]
        if not words:
            continue
        text = "".join(w.text for w in words).strip()
        if lrc.is_credit_line(text):
            continue
        lines.append(Line(text, start, start + dur, words))
    return Lyrics(lines)
