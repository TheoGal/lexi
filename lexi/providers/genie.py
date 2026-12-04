from __future__ import annotations

import json
import re

from .. import http
from ..matching import albums_match, clean_title, matches_duration
from ..model import Line, Lyrics, Sync, TrackInfo
from . import Options, Provider

BASE_URL = "https://www.genie.co.kr"
LYRICS_URL = "https://dn.genie.co.kr/app/purchase/get_msl.asp"
MAX_PROBE = 5

_ROW = re.compile(r'<tr class="list"\s*songid="(\d+)">(.*?)</tr>', re.S)
_ALBUM = re.compile(r'class="albumtitle ellipsis"[^>]*>\s*([^<]+?)\s*<')
_DURATION = re.compile(r'alt="재생시간"\s*/></span>\s*<span class="value">(\d{1,2}):(\d{2})<')


class Genie(Provider):
    id = "genie"
    name = "Genie Music"
    best_sync = Sync.LINE
    note = "Korean songs only, line-by-line. Off by default"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        if not track.has_artist:
            return None
        title = clean_title(track.title)
        if not title:
            return None
        resp = http.get(f"{BASE_URL}/search/searchMain", browser=True,
                        params={"query": f"{title} {track.first_artist}"})
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "Genie search")
        for song_id, album in parse_candidates(resp.text)[:MAX_PROBE]:
            if opts.require_album_match and not albums_match(track.album, album):
                continue
            secs = self._duration(song_id)
            if secs is None or not matches_duration(track, secs, opts.duration_tolerance):
                continue
            lyrics = self._lyrics(song_id)
            if lyrics is not None:
                return lyrics
        return None

    def _duration(self, song_id: str) -> int | None:
        resp = http.get(f"{BASE_URL}/detail/songInfo", browser=True, params={"xgnm": song_id})
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "Genie song page")
        m = _DURATION.search(resp.text)
        return int(m.group(1)) * 60 + int(m.group(2)) if m else None

    def _lyrics(self, song_id: str) -> Lyrics | None:
        resp = http.get(LYRICS_URL, browser=True, params={"path": "a", "songid": song_id})
        if resp.status_code == 500:
            return None
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "Genie lyrics")
        return parse_lyrics(resp.text)


def parse_candidates(body: str) -> list[tuple[str, str]]:
    out = []
    for m in _ROW.finditer(body):
        album = _ALBUM.search(m.group(2))
        out.append((m.group(1), album.group(1) if album else ""))
    return out


def parse_lyrics(body: str) -> Lyrics | None:
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        entries = json.loads(body[start:end + 1])
    except ValueError:
        return None
    if not isinstance(entries, dict) or not entries:
        return None
    lines = []
    for ms, text in entries.items():
        try:
            lines.append(Line(str(text).strip(), int(ms)))
        except ValueError:
            continue
    lines.sort(key=lambda l: l.start)
    lyrics = Lyrics(lines)
    return None if lyrics.is_empty else lyrics
