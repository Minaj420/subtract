"""HLS playlist size reader and its use by AnalysisService; no real network."""

import asyncio
import json
import logging
import threading
import time
from collections.abc import Callable, Generator, Mapping
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import Settings
from app.integrations import hls_size
from app.integrations.hls_size import HlsPlaylistSizeReader
from app.main import create_app
from app.services.analysis_service import AnalysisService, StreamSizeReader
from tests.conftest import FakeAnalyzer
from tests.yt_dlp_samples import playlist_payload, single_video_payload

HOST = "https://manifest.googlevideo.com"
URL = f"{HOST}/api/manifest/hls_playlist/sig/SECRET"
SEGMENT = b"https://r1.googlevideo.com/videoplayback/sgovp/clen%3D150880774%3Bdur%3D9/seg.ts\n"


class PlaylistServer:
    """Local server standing in for every host the reader connects to."""

    def __init__(self) -> None:
        self.status = 200
        self.headers: dict[str, str] = {}
        self.body = b"#EXTM3U\n" + SEGMENT * 3
        self.before_body: Callable[[], object] = lambda: None
        self.hosts: list[str] = []
        self.requests: list[tuple[str, dict[str, str]]] = []


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Generator[PlaylistServer, None, None]:
    state = PlaylistServer()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            state.requests.append((self.path, dict(self.headers)))
            try:
                self.send_response(state.status)
                for name, value in state.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                state.before_body()
                self.wfile.write(state.body)
            except OSError:
                pass  # The reader may hang up early.

        def log_message(self, format: str, *args: Any) -> None:
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    # A short poll keeps every fixture shutdown fast.
    thread = threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True)
    thread.start()

    def connect(host: str, *, timeout: float) -> HTTPConnection:
        state.hosts.append(host)
        return HTTPConnection("127.0.0.1", httpd.server_port, timeout=timeout)

    monkeypatch.setattr(hls_size, "HTTPSConnection", connect)
    yield state
    httpd.shutdown()
    httpd.server_close()
    thread.join()


def _read(url: str = URL) -> int | None:
    return asyncio.run(HlsPlaylistSizeReader().read_sizes({"616": url})).get("616")


@pytest.mark.parametrize("body", [
    SEGMENT * 3,
    b"https://r1.googlevideo.com/x?clen=150880774&dur=9\n",
    SEGMENT + b"https://r1.googlevideo.com/x/clen%3d150880774/y\n",
])
def test_reads_encoded_and_plain_clen(server: PlaylistServer, body: bytes) -> None:
    server.body = body
    assert _read(f"{URL}?a=b") == 150880774
    assert server.hosts == ["manifest.googlevideo.com"]
    path, headers = server.requests[0]
    assert path == "/api/manifest/hls_playlist/sig/SECRET?a=b"
    assert headers["User-Agent"] == "Mozilla/5.0"
    assert "Cookie" not in headers


@pytest.mark.parametrize("body", [
    b"",
    b"#EXTM3U\nhttps://r1.googlevideo.com/x/dur%3D9/seg.ts\n",
    SEGMENT + b"https://r1.googlevideo.com/x/clen%3D7%3B\n",
    b"clen%3D0%3B\n",
    b"clen%3D-5%3B\n",
    b"clen%3D99999999999999999999%3B\n",
    b"clen%3D" + b"9" * 5000 + b"%3B\n",
])
def test_missing_conflicting_or_insane_clen_is_unknown(
    server: PlaylistServer, body: bytes,
) -> None:
    server.body = body
    assert _read() is None


def test_body_is_cut_at_the_limit(server: PlaylistServer) -> None:
    limit = 64 * 1024
    # The limit falls inside the last number; the conflicting rest is unread.
    cut_number = b"clen%3D1508"
    server.body = SEGMENT.ljust(limit - len(cut_number), b"#") + cut_number + b"80774%3B\nclen=7\n"
    assert _read() == 150880774
    # A number that is itself cut is not a size.
    server.body = server.body[len(SEGMENT):].rjust(len(server.body), b"#")
    assert _read() is None


@pytest.mark.parametrize("url", [
    "http://manifest.googlevideo.com/x",
    "file:///etc/passwd",
    "https://evilgooglevideo.com/x",
    "https://googlevideo.com.evil.example/x",
    "https://example.com/googlevideo.com",
    "https://127.0.0.1/x",
    "https://manifest.googlevideo.com:8443/x",
    "https://manifest.googlevideo.com:bad/x",
    "https://user:pass@manifest.googlevideo.com/x",
    "https://user@manifest.googlevideo.com/x",
    "https://[broken/x",
    "",
])
def test_disallowed_urls_are_never_requested(server: PlaylistServer, url: str) -> None:
    assert _read(url) is None
    assert server.hosts == []


@pytest.mark.parametrize("host", ["googlevideo.com", "MANIFEST.googlevideo.com:443"])
def test_exact_domain_and_explicit_default_port_are_allowed(
    server: PlaylistServer, host: str,
) -> None:
    assert _read(f"https://{host}/x") == 150880774


def test_redirect_is_not_followed(server: PlaylistServer) -> None:
    server.status = 302
    server.headers = {"Location": f"{HOST}/elsewhere"}
    assert _read() is None
    assert len(server.requests) == 1


def test_http_error_is_unknown(server: PlaylistServer) -> None:
    server.status = 403
    assert _read() is None


def test_socket_timeout_is_unknown(
    server: PlaylistServer, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(hls_size, "_SOCKET_TIMEOUT_SECONDS", 0.05)
    release = threading.Event()
    server.before_body = lambda: release.wait(5)
    try:
        assert _read() is None
    finally:
        release.set()


def test_total_deadline_keeps_the_sizes_already_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(hls_size, "_TOTAL_TIMEOUT_SECONDS", 0.3)
    release = threading.Event()

    def read(url: str, deadline: float) -> int | None:
        if url == "slow":
            release.wait(5)
        return 42

    monkeypatch.setattr(hls_size, "_read_size", read)

    async def run() -> tuple[dict[str, int], float]:
        started = time.monotonic()
        try:
            sizes = await HlsPlaylistSizeReader().read_sizes({"a": "slow", "b": "fast"})
            return sizes, time.monotonic() - started
        finally:
            release.set()

    sizes, elapsed = asyncio.run(run())
    assert sizes == {"b": 42}
    assert elapsed < 3


class FakeReader:
    def __init__(self, sizes: dict[str, int] | None = None) -> None:
        self.sizes = sizes or {}
        self.error: Exception | None = None
        self.calls: list[dict[str, str]] = []

    async def read_sizes(self, urls: Mapping[str, str]) -> dict[str, int]:
        self.calls.append(dict(urls))
        if self.error is not None:
            raise self.error
        return self.sizes


def _hls(**overrides: Any) -> dict[str, Any]:
    return {
        "format_id": "616", "protocol": "m3u8_native", "ext": "mp4", "url": URL,
        "vcodec": "vp09.00.40.08", "acodec": "none", "width": 1920, "height": 1080,
        "fps": 24.0, "tbr": 6000.0, "format_note": "Premium", **overrides,
    }


def _payload(*videos: dict[str, Any]) -> dict[str, Any]:
    audio = {"format_id": "251", "ext": "webm", "vcodec": "none", "acodec": "opus",
             "abr": 160.0, "filesize": 4_000_000}
    return {**single_video_payload(), "formats": [*videos, audio]}


def _analyze(
    settings: Settings, payload: dict[str, Any], reader: StreamSizeReader | None,
) -> dict[str, Any]:
    """POST an analysis and check that the stored result is the returned one."""
    analyzer = FakeAnalyzer()
    analyzer.result = payload
    application = create_app(settings, analyzer=analyzer)
    application.state.analysis_service = AnalysisService(
        analyzer, application.state.sessionmaker, reader
    )
    with TestClient(application) as client:
        response = client.post("/api/v1/analysis", json={"url": "https://youtu.be/abc123"})
        assert response.status_code == 200
        assert "SECRET" not in response.text
        body: dict[str, Any] = response.json()
        stored = client.get(f"/api/v1/analysis/{body['analysis_id']}").json()["result"]
    assert stored == body
    return body


def _sizes(body: dict[str, Any]) -> dict[str, int | None]:
    return {f["variant_id"]: f["filesize_approx_bytes"] for f in body["formats"]}


def test_blank_rows_and_the_best_clone_are_filled_and_stored(settings: Settings) -> None:
    payload = _payload(_hls(), _hls(format_id="230", height=240, width=426, url=f"{HOST}/b"))
    reader = FakeReader({"616": 150880774})
    body = _analyze(settings, payload, reader)
    assert reader.calls == [{"616": URL, "230": f"{HOST}/b"}]
    assert _sizes(body) == {
        "video-best": 150880774, "video-1080": 150880774, "video-240": None,
        "audio-opus-160": None, "audio-best": None,
    }
    # Nothing but the size differs from an analysis without a reader.
    plain = _analyze(settings, payload, None)
    for entry in body["formats"]:
        entry["filesize_approx_bytes"] = None
    assert body["formats"] == plain["formats"]


@pytest.mark.parametrize("payload", [
    _payload(_hls(filesize=1000)),
    _payload(_hls(filesize_approx=1000)),
    _payload(_hls(protocol="https")),
    _payload(_hls(protocol=None)),
    _payload(_hls(acodec="mp4a.40.2")),
    _payload(_hls(url=None)),
    _payload(_hls(url=["x"])),
    _payload(_hls(), _hls(url=f"{HOST}/other")),
    single_video_payload(),
    playlist_payload(),
])
def test_nothing_to_look_up_makes_no_request(
    settings: Settings, payload: dict[str, Any],
) -> None:
    reader = FakeReader({"616": 5})
    _analyze(settings, payload, reader)
    assert reader.calls == []


def test_reader_error_leaves_the_analysis_successful_and_unlogged(
    settings: Settings, caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    reader = FakeReader()
    reader.error = RuntimeError(URL)
    body = _analyze(settings, _payload(_hls()), reader)
    assert len(reader.calls) == 1
    assert _sizes(body)["video-1080"] is None
    assert "SECRET" not in caplog.text


def test_deadline_leaves_the_analysis_successful(
    settings: Settings, server: PlaylistServer, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(hls_size, "_TOTAL_TIMEOUT_SECONDS", 0.1)
    release = threading.Event()
    server.before_body = lambda: release.wait(5)
    try:
        body = _analyze(settings, _payload(_hls()), HlsPlaylistSizeReader())
    finally:
        release.set()
    assert _sizes(body)["video-1080"] is None


def test_app_wires_the_real_reader(settings: Settings, server: PlaylistServer) -> None:
    analyzer = FakeAnalyzer()
    analyzer.result = _payload(_hls())
    with TestClient(create_app(settings, analyzer=analyzer)) as client:
        body = client.post("/api/v1/analysis", json={"url": "https://youtu.be/abc123"}).json()
    assert _sizes(body)["video-best"] == 150880774
    assert "SECRET" not in json.dumps(body)


def test_cancellation_propagates_during_the_lookup() -> None:
    analyzer = FakeAnalyzer()
    analyzer.result = _payload(_hls())

    async def run() -> None:
        started = asyncio.Event()

        class Blocking:
            async def read_sizes(self, urls: Mapping[str, str]) -> dict[str, int]:
                started.set()
                await asyncio.Event().wait()
                return {}

        service = AnalysisService(analyzer, async_sessionmaker(), Blocking())
        task = asyncio.create_task(service.analyze("https://youtu.be/abc123", None))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
