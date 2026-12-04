"""HTTP helper shared by the providers."""

from __future__ import annotations

import threading
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

import requests

from . import __version__

USER_AGENT = f"Lexi/{__version__} (lyrics downloader; sources as in navidrome-lyrics-plugin)"
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:150.0) Gecko/20100101 Firefox/150.0"
)
TIMEOUT = 15

_local = threading.local()


class ProviderError(Exception):
    """A provider could not answer (network error, unexpected response...)."""


class RateLimited(ProviderError):
    def __init__(self, retry_after: float | None = None):
        super().__init__("rate limited" + (f" for {retry_after:.0f}s" if retry_after else ""))
        self.retry_after = retry_after


def _session() -> requests.Session:
    s = getattr(_local, "session", None)
    if s is None:
        s = requests.Session()
        _local.session = s
    return s


def request(method: str, url: str, *, params=None, headers=None, json=None, data=None,
            browser: bool = False) -> requests.Response:
    h = {"User-Agent": BROWSER_USER_AGENT if browser else USER_AGENT}
    if headers:
        h.update(headers)
    try:
        return _session().request(method, url, params=params, headers=h, json=json, data=data,
                                  timeout=TIMEOUT)
    except requests.RequestException as e:
        raise ProviderError(f"network error: {e.__class__.__name__}") from e


def get(url: str, **kw) -> requests.Response:
    return request("GET", url, **kw)


def post(url: str, **kw) -> requests.Response:
    return request("POST", url, **kw)


def rate_limited(resp: requests.Response) -> RateLimited:
    value = resp.headers.get("Retry-After")
    retry = None
    if value:
        try:
            retry = float(value)
        except ValueError:
            try:
                retry = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError):
                retry = None
    return RateLimited(retry)


def unexpected(resp: requests.Response, what: str) -> ProviderError:
    return ProviderError(f"{what} returned HTTP {resp.status_code}")


def json_of(resp: requests.Response, what: str):
    try:
        return resp.json()
    except ValueError as e:
        raise ProviderError(f"{what} did not return valid JSON") from e
