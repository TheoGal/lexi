"""Title cleanup and album/duration matching, ported from the plugin's ext.rs."""

from __future__ import annotations

from .model import TrackInfo

ALBUM_STOPWORDS = {"the", "a", "an", "and", "of", "&"}
VERSION_MARKERS = {
    "live", "remix", "acoustic", "instrumental", "demo", "karaoke", "cover", "unplugged",
    "session", "alternate", "bootleg", "extended", "orchestral", "reimagined",
}
SAFE_EDITION_TERMS = {
    "deluxe", "edition", "remaster", "remastered", "anniversary", "expanded", "bonus",
    "special", "explicit", "clean", "mono", "stereo", "digital", "vinyl", "reissue", "version",
    "ver", "collectors", "disc", "cd", "part", "volume", "vol", "track", "tracks", "of", "from",
    "super", "box", "set", "complete", "ultimate", "definitive", "legacy", "platinum", "gold",
    "single", "ep", "album", "黑胶版",
}
ALBUM_MATCH_THRESHOLD = 0.8
APOSTROPHES = "'‘’ʼ`´"
DASHES = {"-", "\u2010", "\u2012", "\u2013", "\u2014", "\u2015"}
_BRACKETS = {"(": ")", "[": "]", "{": "}", "（": "）", "【": "】"}


def clean_title(title: str) -> str:
    """Drop bracketed parts and anything after a standalone dash."""
    out = []
    depth = 0
    for c in title:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(c)
    words = []
    for word in "".join(out).split():
        if word in DASHES:
            break
        words.append(word)
    return " ".join(words)


def strip_apostrophes(s: str) -> str:
    return "".join(c for c in s if c not in APOSTROPHES)


def matches_duration(track: TrackInfo, other_secs: float | None, tolerance: float) -> bool:
    if other_secs is None:
        return False
    return abs(float(other_secs) - max(track.duration, 0.0)) <= tolerance


def _matching_close(chars: list[str], i: int) -> int | None:
    open_c = chars[i]
    close_c = _BRACKETS[open_c]
    depth = 0
    for j in range(i, len(chars)):
        if chars[j] == open_c:
            depth += 1
        elif chars[j] == close_c:
            depth -= 1
            if depth == 0:
                return j
    return None


def _is_safe_to_discard(s: str) -> bool:
    words = [w for w in _split_non_alnum(s.lower()) if w]
    return bool(words) and all(w in SAFE_EDITION_TERMS or w[0].isdigit() for w in words)


def _split_non_alnum(s: str) -> list[str]:
    return "".join(c if c.isalnum() else " " for c in s).split()


def _strip_or_unwrap_brackets(s: str) -> str:
    chars = list(s)
    out = []
    i = 0
    while i < len(chars):
        if chars[i] in _BRACKETS:
            end = _matching_close(chars, i)
            if end is not None:
                inner = "".join(chars[i + 1 : end])
                if not _is_safe_to_discard(inner):
                    out.append(" " + inner + " ")
                i = end + 1
                continue
        out.append(chars[i])
        i += 1
    return "".join(out)


def _normalize(s: str) -> str:
    return " ".join(_split_non_alnum(_strip_or_unwrap_brackets(s).lower()))


def _is_numeric(word: str) -> bool:
    return any(c.isdigit() for c in word)


def _levenshtein(a: str, b: str) -> int:
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = curr
    return prev[-1]


def _word_similar(a: str, b: str) -> bool:
    if a == b:
        return True
    max_len = max(len(a), len(b))
    if max_len < 4:
        return False
    return _levenshtein(a, b) * 5 <= max_len


def albums_match(mine: str, other: str) -> bool:
    mine, other = _normalize(mine), _normalize(other)
    if not mine or not other:
        return False
    if mine == other:
        return True
    mine_tokens = [w for w in mine.split() if w not in ALBUM_STOPWORDS]
    other_tokens = [w for w in other.split() if w not in ALBUM_STOPWORDS]
    mine_numbers = [w for w in mine_tokens if _is_numeric(w)]
    other_numbers = [w for w in other_tokens if _is_numeric(w)]
    if len(mine_numbers) != len(other_numbers) or any(x not in other_numbers for x in mine_numbers):
        return False
    mine_words = [w for w in mine_tokens if not _is_numeric(w) and w not in SAFE_EDITION_TERMS]
    other_words = [w for w in other_tokens if not _is_numeric(w) and w not in SAFE_EDITION_TERMS]
    smaller, larger = (mine_words, other_words) if len(mine_words) <= len(other_words) else (other_words, mine_words)
    if not smaller:
        return not larger
    if len(smaller) < 2 and not mine_numbers:
        return len(larger) == 1 and _word_similar(smaller[0], larger[0])
    if any(w in VERSION_MARKERS and not any(_word_similar(s, w) for s in smaller) for w in larger):
        return False
    matched = sum(1 for w in smaller if any(_word_similar(w, o) for o in larger))
    return matched / len(smaller) >= ALBUM_MATCH_THRESHOLD


def artist_in(track: TrackInfo, artist: str) -> bool:
    """Loose artist check used by lrc.red: either name contains the other."""
    if not track.has_artist:
        return True
    artist = artist.lower()
    for name in track.artists:
        name = name.strip().lower()
        if name and (name in artist or artist in name):
            return True
    return False
