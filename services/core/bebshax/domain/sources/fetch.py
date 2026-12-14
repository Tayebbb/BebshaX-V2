"""Fetch URL Sources using a bounded, destination-checked HTTP transport."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin

import httpx

from .robots import robots_allows

_MAX_BYTES = 5 * 1024 * 1024
_TIMEOUT_SECONDS = 10
_MAX_REDIRECTS = 3
_REDIRECTS = {301, 302, 303, 307, 308}
_RETRY_STATUSES = {408, 425, 429}
_USER_AGENT = "BebshaX"
_BLOCKED_MESSAGE = "Source fetch is blocked by policy."


class FetchError(Exception):
    """A permanent fetch failure with a safe, user-facing message."""


class FetchBlocked(FetchError):
    """A permanent policy refusal with a safe audit reason."""

    def __init__(self, reason: str):
        super().__init__("Source response type is unsupported." if reason == "media_type" else _BLOCKED_MESSAGE)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class FetchedSource:
    content: bytes
    media_type: str
    charset: str | None


@dataclass(frozen=True, slots=True)
class _Response:
    status: int
    headers: httpx.Headers
    content: bytes
    charset: str | None


def _parse_url(uri: str) -> httpx.URL:
    if len(uri) > 2048 or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in uri):
        raise FetchBlocked("invalid_destination")
    try:
        url = httpx.URL(uri)
        if (
            url.scheme not in {"http", "https"}
            or "\\" in uri
            or not url.host
            or url.userinfo
            or "%" in url.host
            or url.port not in {None, 80, 443}
        ):
            raise ValueError
    except (httpx.InvalidURL, ValueError):
        raise FetchBlocked("invalid_destination") from None
    return url.copy_with(fragment=None)


async def _resolve_destination(url: httpx.URL) -> str:
    host = url.raw_host.decode("ascii")
    port = url.port or (443 if url.scheme == "https" else 80)
    addresses = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    validated = []
    for _family, _kind, _protocol, _name, address in addresses:
        ip = ipaddress.ip_address(address[0])
        if isinstance(ip, ipaddress.IPv6Address):
            if ip.ipv4_mapped:
                ip = ip.ipv4_mapped
            elif ip.sixtofour or ip.teredo or ip.is_site_local:
                raise FetchBlocked("nonpublic_destination")
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise FetchBlocked("nonpublic_destination")
        validated.append(ip)
    if not validated:
        raise FetchBlocked("unresolved_destination")
    # Prefer IPv4 if both address families are available in this deployment.
    return str(min(validated, key=lambda ip: ip.version))


async def _read_response(response: httpx.Response) -> bytes:
    if response.headers.get("content-encoding", "identity").strip().lower() != "identity":
        raise FetchError("Source server returned an unsupported encoding.")
    content = bytearray()
    async for block in response.aiter_raw(chunk_size=65_536):
        content += block
        if len(content) > _MAX_BYTES:
            raise FetchBlocked("response_size")
    return bytes(content)


async def _request(url: httpx.URL, media_types: frozenset[str] | None) -> _Response:
    address = await _resolve_destination(url)
    # Connect directly to the validated address. Keep the origin for Host and TLS
    # certificate verification, and use a fresh transport for every request.
    transport = httpx.AsyncHTTPTransport(trust_env=False)
    request = httpx.Request(
        "GET",
        url.copy_with(host=address),
        headers={
            "Host": url.netloc.decode("ascii"),
            "User-Agent": _USER_AGENT,
            "Accept-Encoding": "identity",
        },
        extensions={"sni_hostname": url.raw_host.decode("ascii")},
    )
    async with transport:
        response = await transport.handle_async_request(request)
        try:
            body = b""
            if response.status_code == 200:
                media_type = response.headers.get("content-type", "").partition(";")[0].strip().lower()
                if media_types is not None and media_type not in media_types:
                    raise FetchBlocked("media_type")
                body = await _read_response(response)
            return _Response(response.status_code, response.headers, body, response.charset_encoding)
        finally:
            await response.aclose()


class _Fetch:
    def __init__(self) -> None:
        self.redirects = 0
        self.robots: dict[tuple[str, bytes], bytes] = {}

    def follow(self, url: httpx.URL, response: _Response) -> httpx.URL:
        location = response.headers.get("location")
        if self.redirects >= _MAX_REDIRECTS or not location:
            raise FetchBlocked("redirect")
        self.redirects += 1
        try:
            return _parse_url(urljoin(str(url), location))
        except ValueError:
            raise FetchBlocked("redirect") from None

    async def check_robots(self, url: httpx.URL) -> None:
        origin = (url.scheme, url.netloc)
        policy = self.robots.get(origin)
        if policy is None:
            robots = url.copy_with(path="/robots.txt", query=None)
            while True:
                reply = await _request(robots, None)
                if reply.status not in _REDIRECTS:
                    break
                robots = self.follow(robots, reply)
            if reply.status == 200:
                policy = reply.content
            elif reply.status in {401, 403}:
                raise FetchBlocked("robots")
            elif 400 <= reply.status < 500 and reply.status not in _RETRY_STATUSES:
                policy = b""
            else:
                raise RuntimeError("Source robots policy is temporarily unavailable.")
            self.robots[origin] = policy
        allowed = await asyncio.to_thread(
            robots_allows, policy, user_agent=_USER_AGENT, target=url.raw_path.decode("ascii"),
        )
        if not allowed:
            raise FetchBlocked("robots")

    async def get(self, url: httpx.URL, media_types: frozenset[str]) -> FetchedSource:
        while True:
            await self.check_robots(url)
            reply = await _request(url, media_types)
            if reply.status not in _REDIRECTS:
                break
            url = self.follow(url, reply)
        if reply.status in _RETRY_STATUSES or reply.status >= 500:
            raise RuntimeError("Source server is temporarily unavailable.")
        if reply.status != 200:
            raise FetchError("Source server did not return a document.")
        media_type = reply.headers["content-type"].partition(";")[0].strip().lower()
        return FetchedSource(reply.content, media_type, reply.charset)


async def fetch_source(uri: str, *, media_types: frozenset[str]) -> FetchedSource:
    """Check the URL and robots policy and stream the bounded original bytes."""
    try:
        async with asyncio.timeout(_TIMEOUT_SECONDS):
            return await _Fetch().get(_parse_url(uri), media_types)
    except socket.gaierror as exc:
        if exc.errno == socket.EAI_AGAIN:
            raise RuntimeError("Source hostname resolution is temporarily unavailable.") from None
        raise FetchBlocked("unresolved_destination") from None
    except (TimeoutError, httpx.TransportError):
        raise RuntimeError("Source fetch is temporarily unavailable.") from None
