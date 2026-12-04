"""TTML lyrics (Apple Music style) to lines and words."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .model import Line, Lyrics, Word

_SKIP_ROLES = {"x-translation", "x-roman", "x-transliteration"}
_CLOCK = re.compile(r"^(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)$")
_OFFSET = re.compile(r"^(\d+(?:\.\d+)?)(h|m|s|ms)$")


def parse_time(value: str | None) -> int | None:
    if not value:
        return None
    value = value.strip()
    m = _OFFSET.match(value)
    if m:
        n = float(m.group(1))
        factor = {"h": 3_600_000, "m": 60_000, "s": 1000, "ms": 1}[m.group(2)]
        return round(n * factor)
    m = _CLOCK.match(value)
    if not m:
        return None
    a, b, secs = m.groups()
    if a is not None and b is not None:
        hours, mins = int(a), int(b)
    elif a is not None:
        hours, mins = 0, int(a)
    else:
        hours, mins = 0, 0
    return round(((hours * 60 + mins) * 60 + float(secs)) * 1000)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _attr(el: ET.Element, name: str) -> str | None:
    for key, value in el.attrib.items():
        if _local(key) == name:
            return value
    return None


def parse(doc: str) -> Lyrics:
    doc = doc.lstrip("﻿")
    try:
        root = ET.fromstring(doc)
    except ET.ParseError:
        # Some documents use HTML entities the XML parser does not know.
        root = ET.fromstring(re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#)", "&amp;", doc))

    body = next((el for el in root.iter() if _local(el.tag) == "body"), root)
    lines: list[Line] = []
    for p in body.iter():
        if _local(p.tag) != "p":
            continue
        start = parse_time(_attr(p, "begin"))
        end = parse_time(_attr(p, "end"))
        words: list[Word] = []
        _collect(p, words, in_bg=False)
        text = _plain_text(p).strip()
        if words:
            text = "".join(w.text for w in words).strip()
            if start is None:
                start = words[0].start
            if end is None:
                end = max((w.end for w in words if w.end is not None), default=None)
        lines.append(Line(" ".join(text.split()), start, end, words))

    if not any(l.start is not None for l in lines):
        for l in lines:
            l.words = []
    lyrics = Lyrics(lines)
    _fill_word_ends(lyrics.lines)
    return lyrics


def _plain_text(el: ET.Element) -> str:
    parts = [el.text or ""]
    for child in el:
        if _attr(child, "role") in _SKIP_ROLES:
            parts.append(child.tail or "")
            continue
        if _local(child.tag) == "br":
            parts.append(" ")
        else:
            parts.append(_plain_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


def _collect(el: ET.Element, words: list[Word], in_bg: bool) -> None:
    for child in el:
        role = _attr(child, "role")
        if role in _SKIP_ROLES:
            _add_space(words, child.tail)
            continue
        if _local(child.tag) != "span":
            _add_space(words, child.tail)
            continue
        begin = parse_time(_attr(child, "begin"))
        nested = [c for c in child if _local(c.tag) == "span"]
        if role == "x-bg" or (nested and begin is None):
            group: list[Word] = []
            _collect(child, group, in_bg=True)
            if group and role == "x-bg":
                _wrap_parens(group)
                if words and not words[-1].text.endswith(" "):
                    words[-1].text += " "
            words.extend(group)
        elif begin is not None:
            text = "".join(child.itertext())
            if text:
                words.append(Word(text, begin, parse_time(_attr(child, "end"))))
        _add_space(words, child.tail)


def _add_space(words: list[Word], tail: str | None) -> None:
    if tail and not tail.strip() and words and not words[-1].text.endswith(" "):
        words[-1].text += " "
    elif tail and tail.strip() and words:
        words[-1].text += tail


def _wrap_parens(group: list[Word]) -> None:
    first, last = group[0], group[-1]
    if not first.text.lstrip().startswith("("):
        first.text = "(" + first.text.lstrip()
    stripped = last.text.rstrip()
    if not stripped.endswith(")"):
        last.text = stripped + ")" + last.text[len(stripped):]


def _fill_word_ends(lines: list[Line]) -> None:
    for i, line in enumerate(lines):
        nxt = next((l.start for l in lines[i + 1 :] if l.start is not None), None)
        for j, w in enumerate(line.words):
            if w.end is None:
                w.end = line.words[j + 1].start if j + 1 < len(line.words) else (line.end or nxt or w.start)
