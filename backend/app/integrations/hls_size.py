"""Reads a YouTube HLS stream's total size from its own media playlist.

Narrow exception to URL handling living in yt-dlp (ARCHITECTURE.md §50): only
``googlevideo.com`` over https, no redirects, a small bounded read and one
total deadline. ``clen`` is an undocumented YouTube detail; every failure just
means "size unknown". Signed URLs are never logged or returned.
"""

import asyncio
import re
from collections.abc import Mapping
from http.client import HTTPException, HTTPSConnection
from time import monotonic
from urllib.parse import urlsplit

_ALLOWED_DOMAIN = "googlevideo.com"
_MAX_BODY_BYTES = 64 * 1024
_SOCKET_TIMEOUT_SECONDS = 3.0
_TOTAL_TIMEOUT_SECONDS = 4.0
_MAX_SIZE_BYTES = 1 << 40  # 1 TiB: anything larger is not a believable stream.

# The trailing non-digit is required, so a number cut at the read limit is
# never mistaken for a complete one.
_CLEN = re.compile(rb"clen(?:=|%3[Dd])([0-9]+)[^0-9]")


def _request_target(url: str) -> tuple[str, str] | None:
    """``(host, path?query)`` of an allowed playlist URL, else ``None``."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (
        parts.scheme != "https"
        or not (host == _ALLOWED_DOMAIN or host.endswith(f".{_ALLOWED_DOMAIN}"))
        or parts.port not in (None, 443)
        or parts.username is not None
        or parts.password is not None
    ):
        return None
    return host, (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def _parse_size(body: bytes) -> int | None:
    """The one size every ``clen`` agrees on, else ``None``."""
    sizes = {int(value) for value in _CLEN.findall(body)}
    if len(sizes) != 1:
        return None
    size = sizes.pop()
    return size if 0 < size <= _MAX_SIZE_BYTES else None


def _read_size(url: str, deadline: float) -> int | None:
    """Blocking read of one playlist; runs in a worker thread."""
    try:
        target = _request_target(url)
        remaining = deadline - monotonic()
        if target is None or remaining <= 0:
            return None
        host, path = target
        # http.client neither follows redirects nor sends cookies.
        connection = HTTPSConnection(host, timeout=min(_SOCKET_TIMEOUT_SECONDS, remaining))
        try:
            connection.request("GET", path, headers={"User-Agent": "Mozilla/5.0"})
            response = connection.getresponse()
            if response.status != 200:
                return None
            body = b""
            while len(body) < _MAX_BODY_BYTES:
                if monotonic() >= deadline:
                    return None
                chunk = response.read1(_MAX_BODY_BYTES - len(body))
                if not chunk:
                    break
                body += chunk
        finally:
            connection.close()
        return _parse_size(body)
    except (OSError, HTTPException, ValueError):
        return None


class HlsPlaylistSizeReader:
    async def read_sizes(self, urls: Mapping[str, str]) -> dict[str, int]:
        """Sizes by the caller's key; unreadable playlists are left out."""
        if not urls:
            return {}
        deadline = monotonic() + _TOTAL_TIMEOUT_SECONDS
        tasks = {
            asyncio.create_task(asyncio.to_thread(_read_size, url, deadline)): key
            for key, url in urls.items()
        }
        try:
            done, _ = await asyncio.wait(tasks, timeout=_TOTAL_TIMEOUT_SECONDS)
        finally:
            # A late worker thread ends by itself, but its DNS lookup is not
            # covered by the socket timeout.
            for task in tasks:
                task.cancel()
        sizes = {tasks[task]: task.result() for task in done}
        return {key: size for key, size in sizes.items() if size is not None}
