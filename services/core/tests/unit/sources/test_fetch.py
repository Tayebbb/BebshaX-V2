"""Bounded Source HTTP transfers using controlled DNS and HTTP fixtures."""

import asyncio
import socket

import httpx
import pytest

from bebshax.domain.sources.fetch import FetchBlocked, fetch_source


@pytest.fixture
def fetch_fixture(monkeypatch):
    async def fetch(handler):
        async def resolve(host, port, **_kwargs):
            # The transport is mocked. These values only drive address classification.
            ip = "8.8.8.8" if host == "content.example" else "192.0.2.10"
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

        def respond(request):
            assert request.headers["host"] == "content.example"
            assert request.extensions["sni_hostname"] == "content.example"
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return handler(request)

        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
        monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **_kwargs: httpx.MockTransport(respond))
        return await fetch_source("https://content.example/0", media_types=frozenset({"text/plain"}))

    return fetch


@pytest.mark.parametrize("redirects", [3, 4])
def test_fetch_checks_redirect_budget(fetch_fixture, redirects):
    seen = []

    def respond(request):
        hop = int(request.url.path[1:])
        seen.append(hop)
        if hop == redirects:
            return httpx.Response(
                200, headers={"Content-Type": "text/plain"}, stream=httpx.ByteStream(b"evidence"),
            )
        return httpx.Response(302, headers={"Location": f"/{hop + 1}"})

    if redirects == 3:
        assert asyncio.run(fetch_fixture(respond)).content == b"evidence"
    else:
        with pytest.raises(FetchBlocked, match="blocked by policy"):
            asyncio.run(fetch_fixture(respond))
    assert seen == [0, 1, 2, 3]


def test_fetch_rejects_a_nonpublic_redirect_before_connecting(fetch_fixture):
    def respond(request):
        assert request.url.path == "/0"
        return httpx.Response(302, headers={"Location": "https://unavailable.example/article"})

    with pytest.raises(FetchBlocked, match="blocked by policy"):
        asyncio.run(fetch_fixture(respond))


def test_fetch_caps_streamed_bytes(fetch_fixture):
    class OversizedBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(6):
                yield b"x" * 1024 * 1024

    def respond(_request):
        return httpx.Response(200, headers={"Content-Type": "text/plain"}, stream=OversizedBody())

    with pytest.raises(FetchBlocked, match="blocked by policy"):
        asyncio.run(fetch_fixture(respond))
