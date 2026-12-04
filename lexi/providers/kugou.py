from __future__ import annotations

import base64
import re
import zlib

from .. import http, lrc
from ..matching import albums_match, matches_duration
from ..model import Line, Lyrics, Sync, TrackInfo, Word
from . import Options, Provider

SONG_SEARCH_URL = "http://mobilecdn.kugou.com/api/v3/search/song"
LYRICS_SEARCH_URL = "https://lyrics.kugou.com/search"
DOWNLOAD_URL = "https://lyrics.kugou.com/download"

KRC_KEY = bytes([0x40, 0x47, 0x61, 0x77, 0x5E, 0x32, 0x74, 0x47,
                 0x51, 0x36, 0x31, 0x2D, 0xCE, 0xD2, 0x6E, 0x69])
_KRC_LINE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
_KRC_WORD = re.compile(r"<(\d+),(\d+),-?\d+>([^<]*)")


class KuGou(Provider):
    id = "kugou"
    name = "KuGou"
    best_sync = Sync.WORD
    note = "Large Chinese streaming catalog with Western music too, often word-by-word"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        if not track.has_artist:
            return None
        resp = http.get(SONG_SEARCH_URL, browser=True, params={
            "format": "json", "keyword": f"{track.title} {track.first_artist}",
            "page": "1", "pagesize": "10", "showtype": "1",
        })
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "KuGou song search")
        info = ((http.json_of(resp, "KuGou song search") or {}).get("data") or {}).get("info") or []
        song = next(
            (s for s in info
             if s.get("duration") is not None
             and matches_duration(track, s["duration"], opts.duration_tolerance)
             and (not opts.require_album_match or albums_match(track.album, s.get("album_name") or ""))),
            None,
        )
        if song is None:
            return None
        if ((song.get("trans_param") or {}).get("language")) == "纯音乐":
            return Lyrics(instrumental=True)

        resp = http.get(LYRICS_SEARCH_URL, browser=True, params={
            "ver": "1", "man": "yes", "client": "mobi", "keyword": "",
            "duration": str(song.get("duration") or 0), "hash": song.get("hash", ""),
            "album_audio_id": "",
        })
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "KuGou lyrics search")
        candidates = (http.json_of(resp, "KuGou lyrics search") or {}).get("candidates") or []
        if not candidates:
            return None
        cand = candidates[0]

        order = ["word", "line"] if opts.want_words else ["line", "word"]
        for kind in order:
            if kind == "word" and cand.get("krctype", 0) != 0:
                try:
                    lyrics = parse_krc(decrypt_krc(self._download(cand, "krc")))
                except ValueError:
                    continue
                if not lyrics.is_empty:
                    return lyrics
            if kind == "line":
                text = self._download(cand, "lrc").decode("utf-8", "replace")
                if lrc.is_instrumental(text):
                    return Lyrics(instrumental=True)
                if text.strip():
                    lyrics = lrc.parse(text)
                    if not lyrics.is_empty:
                        return lyrics
        return None

    def _download(self, cand: dict, fmt: str) -> bytes:
        resp = http.get(DOWNLOAD_URL, browser=True, params={
            "ver": "1", "client": "pc", "id": str(cand.get("id", "")),
            "accesskey": cand.get("accesskey", ""), "fmt": fmt, "charset": "utf8",
        })
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "KuGou download")
        content = (http.json_of(resp, "KuGou download") or {}).get("content") or ""
        try:
            return base64.b64decode(content)
        except ValueError as e:
            raise http.ProviderError("KuGou returned undecodable lyrics") from e


def decrypt_krc(data: bytes) -> str:
    if len(data) <= 4 or data[:4] != b"krc1":
        raise ValueError("missing krc1 header")
    body = bytes(b ^ KRC_KEY[i % len(KRC_KEY)] for i, b in enumerate(data[4:]))
    try:
        return zlib.decompress(body).decode("utf-8")
    except (zlib.error, UnicodeDecodeError) as e:
        raise ValueError(f"krc decode failed: {e}") from e


def parse_krc(krc: str) -> Lyrics:
    """KRC: [lineStart,lineDur]<offset,dur,0>word... with word times relative to the line."""
    lines = []
    for raw in krc.splitlines():
        m = _KRC_LINE.match(raw.strip())
        if not m:
            continue
        start, dur = int(m.group(1)), int(m.group(2))
        words = [Word(w.group(3), start + int(w.group(1)), start + int(w.group(1)) + int(w.group(2)))
                 for w in _KRC_WORD.finditer(m.group(3))]
        words = [w for w in words if w.text]
        if not words:
            continue
        text = "".join(w.text for w in words).strip()
        if lrc.is_credit_line(text):
            continue
        lines.append(Line(text, start, start + dur, words))
    return Lyrics(lines)
