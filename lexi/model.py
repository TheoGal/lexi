"""Shared data types: the track being looked up and the lyrics found for it."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class Sync(IntEnum):
    """How precisely lyrics are timed. Lower is better."""

    WORD = 0
    LINE = 1
    PLAIN = 2

    @property
    def label(self) -> str:
        return {Sync.WORD: "word-by-word", Sync.LINE: "line-by-line", Sync.PLAIN: "plain"}[self]


@dataclass
class TrackInfo:
    title: str
    artists: list[str]
    album: str = ""
    duration: float = 0.0  # seconds

    @property
    def first_artist(self) -> str:
        return self.artists[0] if self.artists else ""

    def all_artists(self, sep: str) -> str:
        return sep.join(self.artists)

    @property
    def has_artist(self) -> bool:
        return bool(self.artists)

    @property
    def label(self) -> str:
        if self.artists and self.title:
            return f"{self.first_artist} - {self.title}"
        return self.title or self.first_artist


@dataclass
class Word:
    text: str
    start: int  # ms
    end: int | None = None  # ms

    @property
    def is_separator(self) -> bool:
        return not self.text.strip()


@dataclass
class Line:
    text: str
    start: int | None = None  # ms, None for plain lines
    end: int | None = None  # ms
    words: list[Word] = field(default_factory=list)

    @property
    def is_blank(self) -> bool:
        return not self.text.strip()


@dataclass
class Lyrics:
    lines: list[Line] = field(default_factory=list)
    instrumental: bool = False

    @property
    def sync(self) -> Sync:
        if self.instrumental:
            return Sync.PLAIN
        content = [l for l in self.lines if not l.is_blank]
        if any(l.words for l in content):
            return Sync.WORD
        if any(l.start is not None for l in content):
            return Sync.LINE
        return Sync.PLAIN

    @property
    def is_empty(self) -> bool:
        return not self.instrumental and all(l.is_blank for l in self.lines)

    @property
    def is_censored(self) -> bool:
        return any(_is_masked(tok) for l in self.lines for tok in l.text.split())

    @classmethod
    def plain(cls, text: str) -> "Lyrics":
        text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
        lines = [Line(t.strip()) for t in text.split("\n")]
        while lines and lines[0].is_blank:
            lines.pop(0)
        while lines and lines[-1].is_blank:
            lines.pop()
        return cls(lines)


def _is_masked(token: str) -> bool:
    if "*" not in token:
        return False
    inner = token.strip("*")
    wrapped = token.startswith("*") and token.endswith("*")
    return not (wrapped and "*" not in inner and any(c.isalpha() for c in inner))
