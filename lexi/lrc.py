"""LRC and enhanced LRC (ELRC): parsing, cleanup and rendering.

The cleanup rules (credit lines, metadata tags, "Artist - Title" headers,
short blank gaps) follow the Navidrome lyrics plugin's lrc.rs.
"""

from __future__ import annotations

import re

from .model import Line, Lyrics, Word

TITLE_HEADER_MAX_SECS = 5.0
BLANK_GAP_MIN_SECS = 5.0
MAX_INSTRUMENTAL_TIMED_LINES = 3
INSTRUMENTAL_MARKERS = ("instrumental", "纯音乐", "no lyrics")
PLACEHOLDER_MARKERS = INSTRUMENTAL_MARKERS + ("请欣赏", "暂无歌词")
KEEP_TAGS = ("offset",)

CREDIT_ROLES = (
    "adapt", "album", "arrang", "artist", "author", "beat", "choir", "chorus", "compil",
    "compos", "conduct", "copyright", "direct", "edit", "engineer", "harmon", "instrument",
    "lyric", "master", "melod", "mix", "music", "orchestrat", "perform", "produc", "program",
    "publish", "record", "repertoire", "sampl", "sing", "songwrit", "sound", "title",
    "translat", "vocal", "word", "writ",
)
CREDIT_INSTRUMENTS = (
    "accordion", "banjo", "bass", "bongo", "brass", "cello", "clarinet", "conga", "cymbal",
    "drum", "fiddle", "flute", "guitar", "harp", "horn", "kalimba", "key", "mandolin",
    "marimba", "oboe", "orchestra", "organ", "percussion", "piano", "sax", "shaker", "sitar",
    "string", "synth", "tambourine", "timpani", "trombone", "trumpet", "tuba", "turntable",
    "ukulele", "viol", "whistle", "woodwind", "xylophone",
)
CREDIT_FILLERS = {
    "acoustic", "additional", "addl", "all", "and", "assistant", "associate", "asst", "at",
    "background", "backing", "by", "co", "digital", "electric", "executive", "extra", "feat",
    "featuring", "for", "ft", "guest", "in", "junior", "lead", "live", "main", "of", "on",
    "or", "original", "other", "owner", "second", "senior", "session", "slide", "steel",
    "studio", "the", "uncredited", "with",
}
CREDIT_LABELS_CJK = (
    "作词", "作曲", "编曲", "制作", "监制", "录音", "混音", "母带", "出品", "翻译", "和声", "演唱",
    "吉他", "贝斯", "键盘", "钢琴", "弦乐", "鼓",
    "作詞", "編曲", "작사", "작곡", "편곡",
)
CREDIT_LABELS_EXACT = {"词", "曲", "詞"}

_WORD_TAG = re.compile(r"<(\d+(?::\d+){1,2}(?:\.\d+)?)>")
_ALNUM_SPLIT = re.compile(r"[^\w]+", re.UNICODE)

# ---------------------------------------------------------------- timestamps


def format_timestamp(ms: int) -> str:
    cs = (max(ms, 0) + 5) // 10
    hundredths = cs % 100
    total_secs = cs // 100
    secs = total_secs % 60
    total_mins = total_secs // 60
    if total_mins < 100:
        return f"{total_mins:02d}:{secs:02d}.{hundredths:02d}"
    return f"{total_mins // 60:02d}:{total_mins % 60:02d}:{secs:02d}.{hundredths:02d}"


def parse_time(tag: str) -> float | None:
    """Seconds from "mm:ss.xx" or "hh:mm:ss.xx" (fraction optional), else None."""
    fields = tag.strip().split(":")
    if len(fields) == 2:
        hours, mins, secs = "0", fields[0], fields[1]
    elif len(fields) == 3:
        hours, mins, secs = fields
    else:
        return None
    if not (hours.isdigit() and mins.isdigit()):
        return None
    if not secs or not all(c.isdigit() or c == "." for c in secs) or secs.count(".") > 1:
        return None
    if secs.startswith("."):
        return None
    return (int(hours) * 60 + int(mins)) * 60 + float(secs)


def _split_line(line: str) -> tuple[str | None, str] | None:
    """(first bracket content, rest) for lines that start with a tag."""
    trimmed = line.lstrip("﻿").strip()
    if not trimmed.startswith("["):
        return None
    end = trimmed.find("]")
    if end < 0:
        return None
    return trimmed[1:end], trimmed[end + 1 :]


def _time_of(line: str) -> float | None:
    parts = _split_line(line)
    return parse_time(parts[0]) if parts else None


def strip_word_tags(text: str) -> str:
    return _WORD_TAG.sub("", text)


def is_synced(text: str) -> bool:
    return any(_time_of(l) is not None for l in text.splitlines())


def is_instrumental(text: str) -> bool:
    timed = sum(1 for l in text.splitlines() if _time_of(l) is not None)
    if timed > MAX_INSTRUMENTAL_TIMED_LINES:
        return False
    lower = text.lower()
    return any(m in lower for m in INSTRUMENTAL_MARKERS)


# ------------------------------------------------------------------- cleanup


def _credit_label(text: str) -> str | None:
    idx = [i for i in (text.find(":"), text.find("：")) if i >= 0]
    if not idx:
        return None
    return text[: min(idx)].rstrip()


def is_credit_line(text: str) -> bool:
    label = _credit_label(strip_word_tags(text).lstrip())
    if label is None:
        return False
    if label.strip() in CREDIT_LABELS_EXACT or any(l in label for l in CREDIT_LABELS_CJK):
        return True
    named_role = False
    for word in _ALNUM_SPLIT.split(label):
        word = word.replace("_", "")
        if len(word) < 2:
            continue
        word = word.lower()
        if word.startswith(CREDIT_ROLES) or word.startswith(CREDIT_INSTRUMENTS):
            named_role = True
        elif not (word in CREDIT_FILLERS or word.isdigit()):
            return False
    return named_role


def _is_title_header(text: str) -> bool:
    plain = strip_word_tags(text)
    return (" - " in plain or " \u2014 " in plain) and any(c.isalpha() for c in plain)


def _is_droppable_metadata(line: str) -> bool:
    parts = _split_line(line)
    content = parts[0] if parts else ""
    if ":" not in content:
        return True
    return content.split(":", 1)[0].strip().lower() not in KEEP_TAGS


def sanitize(text: str) -> str:
    kept: list[str] = []
    first_time_seen = False
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        trimmed = raw.lstrip("﻿").strip()
        parts = _split_line(trimmed)
        if parts is not None:
            secs = parse_time(parts[0])
            if secs is not None:
                lyric = parts[1]
                if not first_time_seen:
                    first_time_seen = True
                    if secs < TITLE_HEADER_MAX_SECS and _is_title_header(lyric):
                        continue
                if is_credit_line(lyric):
                    continue
                kept.append(trimmed)
                continue
            if _is_droppable_metadata(trimmed):
                continue
            kept.append(trimmed)
            continue
        if is_credit_line(trimmed):
            continue
        kept.append(trimmed)

    out = []
    for i, line in enumerate(kept):
        if _is_blank_timed(line):
            start = _time_of(line)
            nxt = _time_of(kept[i + 1]) if i + 1 < len(kept) else None
            if nxt is not None and nxt - start < BLANK_GAP_MIN_SECS:
                continue
        out.append(line)
    return "\n".join(out)


def _is_blank_timed(line: str) -> bool:
    parts = _split_line(line)
    return bool(parts) and parse_time(parts[0]) is not None and not strip_word_tags(parts[1]).strip()


# ------------------------------------------------------------------- parsing


def parse(text: str, clean: bool = True) -> Lyrics:
    """Parse LRC or ELRC text. Untimed text becomes plain lyrics."""
    if clean:
        text = sanitize(text)
    if not is_synced(text):
        return Lyrics.plain("\n".join(l for l in text.split("\n") if not _metadata_only(l)))

    offset = 0
    entries: list[tuple[int, int, Line]] = []
    for order, raw in enumerate(text.split("\n")):
        rest = raw.strip()
        times: list[float] = []
        while rest.startswith("["):
            end = rest.find("]")
            if end < 0:
                break
            tag = rest[1:end]
            secs = parse_time(tag)
            if secs is not None:
                times.append(secs)
            elif tag.lower().startswith("offset:"):
                try:
                    offset = int(tag.split(":", 1)[1].strip())
                except ValueError:
                    pass
            else:
                break
            rest = rest[end + 1 :]
        if not times:
            continue  # untimed text inside synced lyrics cannot be placed
        for secs in times:
            start = round(secs * 1000)
            line = _parse_words(rest, start)
            entries.append((start, order, line))

    entries.sort(key=lambda e: (e[0], e[1]))
    lines = [e[2] for e in entries]
    if offset:
        for line in lines:
            line.start = max(0, line.start - offset)
            for w in line.words:
                w.start = max(0, w.start - offset)
                if w.end is not None:
                    w.end = max(0, w.end - offset)
    _fill_ends(lines)
    return Lyrics(lines)


def _metadata_only(line: str) -> bool:
    parts = _split_line(line)
    return bool(parts) and not parts[1].strip() and parse_time(parts[0]) is None


def _parse_words(text: str, line_start: int) -> Line:
    pieces = _WORD_TAG.split(text)
    if len(pieces) == 1:
        return Line(text.strip(), line_start)
    words: list[Word] = []
    lead = pieces[0]
    for i in range(1, len(pieces), 2):
        secs = parse_time(pieces[i])
        if secs is None:
            continue
        ms = round(secs * 1000)
        word_text = pieces[i + 1] if i + 1 < len(pieces) else ""
        if words and words[-1].end is None:
            words[-1].end = ms
        if word_text:
            words.append(Word(word_text, ms))
        elif words:
            words[-1].end = ms
    if lead.strip():
        words.insert(0, Word(lead, line_start, words[0].start if words else None))
    line_text = "".join(w.text for w in words).strip()
    if not words:
        return Line(line_text, line_start)
    end = max((w.end for w in words if w.end is not None), default=None)
    return Line(line_text, line_start, end, words)


def _fill_ends(lines: list[Line]) -> None:
    """Give words without an end the start of the next word or line."""
    for i, line in enumerate(lines):
        nxt = lines[i + 1].start if i + 1 < len(lines) else None
        for j, w in enumerate(line.words):
            if w.end is None:
                w.end = line.words[j + 1].start if j + 1 < len(line.words) else (line.end or nxt or w.start)
        if line.words and line.end is None:
            line.end = line.words[-1].end


# ----------------------------------------------------------------- rendering

AUDIBLE_PAUSE_MS = 150
IMPLAUSIBLE_WORD_MS = 40


def _holds_pause(word_ms: int, gap_ms: int) -> bool:
    return gap_ms >= AUDIBLE_PAUSE_MS and word_ms >= IMPLAUSIBLE_WORD_MS


def _fold_separators(words: list[Word]) -> list[Word]:
    out: list[Word] = []
    for w in words:
        if w.is_separator and out and not _holds_pause(out[-1].end - out[-1].start, w.end - w.start):
            out[-1] = Word(out[-1].text + w.text, out[-1].start, w.end)
            continue
        out.append(Word(w.text, w.start, w.end))
    return out


def _split_pauses(words: list[Word]) -> list[Word]:
    out: list[Word] = []
    for i, w in enumerate(words):
        nxt = words[i + 1] if i + 1 < len(words) else None
        spoken = w.text.rstrip()
        if (
            nxt is not None
            and _holds_pause(w.end - w.start, nxt.start - w.end)
            and spoken
            and len(spoken) < len(w.text)
        ):
            out.append(Word(spoken, w.start, w.end))
            out.append(Word(w.text[len(spoken):], w.end, nxt.start))
            continue
        out.append(Word(w.text, w.start, w.end))
    return out


def render_elrc_line(line: Line) -> str | None:
    words = [Word(w.text, w.start, w.end if w.end is not None else w.start) for w in line.words]
    tokens = _split_pauses(_fold_separators(words))
    if not tokens:
        return None
    buf = [f"[{format_timestamp(line.start)}]"]
    for t in tokens:
        buf.append(f"<{format_timestamp(t.start)}>{t.text}")
    buf.append(f"<{format_timestamp(tokens[-1].end)}>")
    return "".join(buf)
