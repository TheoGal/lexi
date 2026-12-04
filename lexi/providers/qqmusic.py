from __future__ import annotations

import re

from .. import http, lrc
from ..matching import albums_match, matches_duration
from ..model import Line, Lyrics, Sync, TrackInfo, Word
from . import Options, Provider, qrc

LITE_URL = "https://shu6.y.qq.com/cgi-bin/musicu.fcg"
DESKTOP_URL = "https://u.y.qq.com/cgi-bin/musicu.fcg"
SEARCH_MODULE = "music.search.SearchCgiService"
LYRIC_MODULE = "music.musichallSong.PlayLyricInfo"

_QRC_LINE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
_QRC_WORD = re.compile(r"\((\d+),(\d+)\)")


class QQMusic(Provider):
    id = "qqmusic"
    name = "QQ Music"
    best_sync = Sync.WORD
    note = "Large Chinese streaming catalog with Western music too, word-by-word"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        if not track.has_artist:
            return None
        query = f"{track.title} {track.first_artist}"
        param = {"query": query, "search_type": 0, "num_per_page": 5, "page_num": 1}
        try:
            data = self._request(LITE_URL, SEARCH_MODULE, "DoSearchForQQMusicLite", param)
            songs = ((data.get("body") or {}).get("item_song")) or []
        except http.ProviderError:
            data = self._request(DESKTOP_URL, SEARCH_MODULE, "DoSearchForQQMusicDesktop", param)
            songs = (((data.get("body") or {}).get("song") or {}).get("list")) or []

        song = next(
            (s for s in songs
             if matches_duration(track, s.get("interval") or 0, opts.duration_tolerance)
             and (not opts.require_album_match or albums_match(track.album, (s.get("album") or {}).get("name") or ""))),
            None,
        )
        if song is None:
            return None

        lparam = {"songID": song["id"], "qrc": 1, "crypt": 1, "trans": 0}
        try:
            data = self._request(LITE_URL, LYRIC_MODULE, "GetPlayLyricInfo", lparam)
        except http.ProviderError:
            data = self._request(DESKTOP_URL, LYRIC_MODULE, "GetPlayLyricInfo", lparam)
        encrypted = data.get("lyric") or ""
        if not encrypted:
            return None
        try:
            content = qrc.extract_lyric_content(qrc.decrypt(encrypted))
        except ValueError:
            return None
        if not content:
            return None

        if not qrc.is_qrc(content):
            if lrc.is_instrumental(content):
                return Lyrics(instrumental=True)
            lyrics = lrc.parse(content)
            return None if lyrics.is_empty else lyrics
        lyrics = parse_qrc(content)
        return None if lyrics.is_empty else lyrics

    @staticmethod
    def _request(endpoint: str, module: str, method: str, param: dict) -> dict:
        body = {"request": {"module": module, "method": method, "param": param}}
        resp = http.post(endpoint, json=body, browser=True)
        if resp.status_code != 200:
            raise http.unexpected(resp, "QQ Music")
        parsed = http.json_of(resp, "QQ Music") or {}
        _check(parsed.get("code"))
        req = parsed.get("request") or {}
        _check(req.get("code"))
        data = req.get("data")
        if not isinstance(data, dict):
            raise http.ProviderError("QQ Music response has no data")
        return data


def _check(code) -> None:
    if code == 0:
        return
    if code == 2001:
        raise http.RateLimited()
    raise http.ProviderError(f"QQ Music error code {code}")


def parse_qrc(content: str) -> Lyrics:
    """QRC: [lineStart,lineDur]word(wordStart,wordDur)word(...) with absolute ms."""
    lines = []
    for raw in content.splitlines():
        m = _QRC_LINE.match(raw.strip())
        if not m:
            continue
        start, dur = int(m.group(1)), int(m.group(2))
        body = m.group(3)
        words = []
        cursor = 0
        for w in _QRC_WORD.finditer(body):
            text = body[cursor:w.start()]
            cursor = w.end()
            words.append(Word(text, int(w.group(1)), int(w.group(1)) + int(w.group(2))))
        words = [w for w in words if w.text]
        if not words:
            continue
        text = "".join(w.text for w in words).strip()
        if lrc.is_credit_line(text):
            continue
        lines.append(Line(text, start, start + dur, words))
    return Lyrics(lines)
