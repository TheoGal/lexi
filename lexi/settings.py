"""Settings saved between runs, in %APPDATA%\\Lexi on Windows."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .providers import DEFAULT_ENABLED, all_providers


def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    d = base / "Lexi"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class ProviderSetting:
    id: str
    enabled: bool


def _default_providers() -> list[ProviderSetting]:
    return [ProviderSetting(p.id, p.id in DEFAULT_ENABLED) for p in all_providers()]


@dataclass
class Settings:
    folder: str = ""
    recursive: bool = True
    providers: list[ProviderSetting] = field(default_factory=_default_providers)
    mode: str = "priority"
    duration_tolerance: float = 3.0
    require_album_match: bool = False
    prefer_uncensored: bool = False
    write_lrc: bool = True
    write_elrc: bool = False
    write_txt: str = "fallback"
    write_instrumental: bool = False
    gap_lines: bool = True
    skip_existing: bool = True
    overwrite: bool = False
    output_dir: str = ""
    threads: int = 3
    remember_days: int = 7
    geometry: str = ""
    theme: str = "light"
    language: str = "en"

    def save(self) -> None:
        path = config_dir() / "settings.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        os.replace(tmp, path)

    @classmethod
    def load(cls) -> "Settings":
        path = config_dir() / "settings.json"
        s = cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return s
        for key, value in data.items():
            if key == "providers" or not hasattr(s, key):
                continue
            if isinstance(value, type(getattr(s, key))) or (
                isinstance(getattr(s, key), float) and isinstance(value, int)
            ):
                setattr(s, key, value)
        known = {p.id for p in all_providers()}
        saved = []
        for item in data.get("providers") or []:
            if isinstance(item, dict) and item.get("id") in known and item["id"] not in {p.id for p in saved}:
                saved.append(ProviderSetting(item["id"], bool(item.get("enabled"))))
        # Providers added in a later version go to the end, switched off.
        for p in all_providers():
            if p.id not in {x.id for x in saved}:
                saved.append(ProviderSetting(p.id, False))
        s.providers = saved if data.get("providers") else _default_providers()
        return s
