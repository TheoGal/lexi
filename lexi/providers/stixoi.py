from __future__ import annotations

import json
import re

from .. import http
from ..matching import clean_title
from ..model import Lyrics, Sync, TrackInfo
from . import Options, Provider

BASE_URL = "https://stixoi.info"
MAX_PROBE = 8
_SONG_LINK = re.compile(rb'"href":"/songs/(\d+)"')

_FOLD = str.maketrans({
    "ά": "α", "έ": "ε", "ή": "η", "ί": "ι", "ϊ": "ι", "ΐ": "ι", "ό": "ο", "ύ": "υ", "ϋ": "υ",
    "ΰ": "υ", "ώ": "ω", "ς": "σ", "á": "a", "à": "a", "â": "a", "ä": "a", "ã": "a", "å": "a",
    "é": "e", "è": "e", "ê": "e", "ë": "e", "í": "i", "ì": "i", "î": "i", "ï": "i", "ó": "o",
    "ò": "o", "ô": "o", "ö": "o", "õ": "o", "ú": "u", "ù": "u", "û": "u", "ü": "u", "ñ": "n",
    "ç": "c",
})


class Stixoi(Provider):
    id = "stixoi"
    name = "stixoi.info"
    best_sync = Sync.PLAIN
    note = "Greek songs only, plain text. Titles must be in Greek to match"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        title = clean_title(track.title)
        if not title:
            return None
        artist = track.first_artist
        combined = f"{title} {artist}" if artist else title
        text = self._find(combined, title, artist)
        if text is None and combined != title:
            text = self._find(title, title, artist)
        if text is None:
            return None
        lyrics = Lyrics.plain(text)
        return None if lyrics.is_empty else lyrics

    def _find(self, query: str, title: str, artist: str) -> str | None:
        for song_id in self._search(query)[:MAX_PROBE]:
            song = self._song(song_id)
            if not song or not str(song.get("lyrics") or "").strip():
                continue
            if not _title_equal(title, song.get("title") or ""):
                continue
            credits = [*song.get("singers", []), *song.get("composers", []), *song.get("lyricists", [])]
            if _artist_matches(artist, [c for c in credits if isinstance(c, str)]):
                return song["lyrics"]
        return None

    def _search(self, query: str) -> list[str]:
        resp = http.get(f"{BASE_URL}/search", browser=True, headers={"RSC": "1"},
                        params={"q": query, "scope": "songs"})
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "stixoi.info search")
        ids: list[str] = []
        for m in _SONG_LINK.finditer(resp.content):
            sid = m.group(1).decode()
            if sid not in ids:
                ids.append(sid)
        return ids

    def _song(self, song_id: str) -> dict | None:
        resp = http.get(f"{BASE_URL}/songs/{song_id}", browser=True, headers={"RSC": "1"})
        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "stixoi.info song")
        return parse_song_page(resp.content, song_id)


def parse_song_page(body: bytes, song_id: str) -> dict | None:
    anchor = f'"song":{{"id":{song_id}'.encode()
    pos = body.find(anchor)
    if pos < 0:
        return None
    start = body.find(b"{", pos)
    end = _object_end(body, start)
    if end is None:
        return None
    try:
        song = json.loads(body[start:end].decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    lyrics = song.get("lyrics")
    if isinstance(lyrics, str):
        resolved = _resolve_reference(body, lyrics)
        if resolved is not None:
            song["lyrics"] = resolved
    for key in ("singers", "composers", "lyricists"):
        if not isinstance(song.get(key), list):
            song[key] = []
    return song


def _object_end(data: bytes, start: int) -> int | None:
    depth = 0
    in_string = False
    escaped = False
    for i in range(start, len(data)):
        b = data[i]
        if in_string:
            if b == 0x5C and not escaped:
                escaped = True
            elif b == 0x22 and not escaped:
                in_string = False
            else:
                escaped = False
            continue
        if b == 0x22:
            in_string = True
        elif b == 0x7B:
            depth += 1
        elif b == 0x7D:
            depth -= 1
            if depth == 0:
                return i + 1
    return None


def _resolve_reference(body: bytes, value: str) -> str | None:
    """React Server Components put long text in chunks: "$1a" -> "1a:T<hexlen>,<text>"."""
    if not value.startswith("$"):
        return None
    chunk = value[1:]
    if not chunk or not all(c in "0123456789abcdefABCDEF" for c in chunk):
        return None
    marker = f"{chunk}:T".encode()
    pos = 0
    while True:
        idx = body.find(marker, pos)
        if idx < 0:
            return None
        if idx == 0 or body[idx - 1] == 0x0A:
            break
        pos = idx + 1
    after = idx + len(marker)
    comma = body.find(b",", after)
    if comma < 0:
        return None
    try:
        length = int(body[after:comma], 16)
    except ValueError:
        return None
    text = body[comma + 1 : comma + 1 + length]
    try:
        return text.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _normalize(s: str) -> str:
    return "".join(c for c in s.lower().translate(_FOLD) if c.isalnum())


def _tokens(s: str) -> list[str]:
    folded = "".join(c if c.isalnum() else " " for c in s.lower().translate(_FOLD))
    return [_collapse_doubles(t) for t in folded.split()]


def _collapse_doubles(s: str) -> str:
    out = []
    for c in s:
        if not out or out[-1] != c:
            out.append(c)
    return "".join(out)


def _title_equal(a: str, b: str) -> bool:
    a = _normalize(a)
    return bool(a) and a == _normalize(b)


def _artist_matches(artist: str, credits: list[str]) -> bool:
    want = _tokens(artist)
    if not want:
        return False
    return any(all(t in set(_tokens(name)) for t in want) for name in credits)
