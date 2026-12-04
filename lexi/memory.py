"""Remembers tracks that had no lyrics, so rescans don't ask the providers again."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from .settings import config_dir


class NotFoundMemory:
    def __init__(self, days: int):
        self.days = days
        self.path = config_dir() / "not_found.json"
        self._lock = threading.Lock()
        try:
            self._data: dict[str, float] = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._data = {}
        cutoff = time.time() - days * 86400
        self._data = {k: v for k, v in self._data.items() if isinstance(v, (int, float)) and v > cutoff}

    def recently_missed(self, path: Path) -> bool:
        if self.days <= 0:
            return False
        with self._lock:
            return str(path) in self._data

    def mark(self, path: Path) -> None:
        with self._lock:
            self._data[str(path)] = time.time()

    def forget(self, path: Path) -> None:
        with self._lock:
            self._data.pop(str(path), None)

    def clear(self) -> None:
        with self._lock:
            self._data = {}
        self.save()

    def save(self) -> None:
        with self._lock:
            data = dict(self._data)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, self.path)
