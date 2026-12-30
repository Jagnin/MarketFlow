"""Fetch a public HTTPS feed directly. Never request article or redirect URLs."""

import ipaddress
import re
import socket
import ssl
import unicodedata
from contextlib import suppress
from dataclasses import dataclass
from http.client import HTTPException, HTTPResponse, HTTPSConnection
from queue import Empty, Queue
from threading import BoundedSemaphore, Thread, Timer
from time import monotonic
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from app import __version__
from app.prompts.schemas import _CREDENTIAL

MAX_BYTES = 1024 * 1024
TIMEOUT = 15
_DNS_SLOTS = BoundedSemaphore(4)
_INVALID = "请使用公开 HTTPS 订阅地址，仅支持默认端口，勿填写凭据或私人订阅链接。"
_PRIVATE = "订阅地址指向本机、内网或保留地址，已阻止采集。"
_LATE = "订阅源响应超时，请稍后再试。"
_LARGE = "订阅内容超过 1 MiB，请换用精简订阅源。"
_TOKEN = re.compile(
    r"(?:[?&;/]|^)(?:[^?&;/=]*(?:token|secret|password|passwd|auth|session|key|signature)"
    r"|sig|sid|pwd|jwt|credential|code|private)(?:=|/)|[?&;][a-z0-9_~-]{32,}(?:&|$)",
    re.I,
)
_ETAG = re.compile(r'(?:W/)?"[!#-~]{0,250}"')
_DATE = re.compile(r"[A-Za-z]{3}, \d\d [A-Za-z]{3} \d{4} \d\d:\d\d:\d\d GMT", re.ASCII)


class FeedError(Exception):
    """Messages must be safe to show, even when the server returned private data."""


@dataclass(frozen=True)
class Downloaded:
    body: bytes | None
    etag: str | None
    modified: str | None


def _public(address: str) -> None:
    ip = ipaddress.ip_address(address)
    if not ip.is_global or ip.is_multicast or ip.is_reserved or "%" in address:
        raise FeedError(_PRIVATE)
    # Exclude embedded addresses, transition protocols and translation prefixes.
    if ip.version == 6 and (
        ip not in ipaddress.ip_network("2000::/3") or ip.sixtofour or ip.teredo
    ):
        raise FeedError(_PRIVATE)


def _hostname(host: str) -> str:
    if "%" in host:
        raise FeedError(_INVALID)
    host = host.encode("idna").decode("ascii").lower()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        labels = host.split(".")
        if (
            len(host) > 253
            or len(labels) < 2
            or not re.search("[a-z]", labels[-1])
            or re.fullmatch("0x[0-9a-f]+", labels[-1])
            or host.endswith(
                (".internal", ".local", ".localhost", ".lan", ".onion", ".arpa", ".localdomain")
            )
            or any(not re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s) for s in labels)
        ):
            raise FeedError(_INVALID) from None
        return host
    _public(host)
    return f"[{ip}]" if ip.version == 6 else str(ip)


def validate_url(url: str) -> str:
    """Canonicalize without a DNS query. Validation repeats on every actual request."""
    try:
        if not 1 <= len(url) <= 500 or "#" in url or any(c.isspace() for c in url):
            raise FeedError(_INVALID)
        decoded = unicodedata.normalize("NFKC", unquote(url, errors="strict"))
        if (
            "\\" in decoded
            or any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in decoded)
            or _CREDENTIAL.search(decoded)
            or _TOKEN.search(decoded)
            or re.search("%(?![0-9a-fA-F]{2})", url)
            or re.search("%[0-9a-fA-F]{2}", decoded)
        ):
            raise FeedError(_INVALID)
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or "@" in parts.netloc
            or ("[" in parts.netloc and ":" not in parts.hostname)
            or parts.netloc.endswith(":")
            or parts.port not in (None, 443)
        ):
            raise FeedError(_INVALID)
        authority = _hostname(parts.hostname)
        safe = "/:@!$&'()*+,;=-._~%"
        path = quote(parts.path or "/", safe=safe)
        query = quote(parts.query, safe=safe + "?")
        canonical = urlunsplit(("https", authority, path, query, ""))
        if len(canonical) > 500:
            raise FeedError(_INVALID)
        return canonical
    except ValueError:
        raise FeedError(_INVALID) from None


def _resolve(host: str):
    # The OS resolver has no portable timeout. Cap outstanding lookups if it stalls.
    answers = Queue()

    def lookup():
        try:
            answers.put(socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM))
        except OSError, UnicodeError:
            answers.put([])
        finally:
            _DNS_SLOTS.release()

    if not _DNS_SLOTS.acquire(blocking=False):
        raise FeedError(_LATE)
    try:
        Thread(target=lookup, daemon=True).start()
    except RuntimeError:
        _DNS_SLOTS.release()
        raise FeedError(_LATE) from None
    try:
        addresses = answers.get(timeout=min(5, TIMEOUT))
    except Empty:
        raise FeedError(_LATE) from None
    if not addresses:
        raise FeedError("无法解析订阅源域名，请检查地址和网络连接。")
    for family, _, _, _, address in addresses:
        if family not in (socket.AF_INET, socket.AF_INET6) or address[1] != 443:
            raise FeedError(_PRIVATE)
        _public(address[0])
    return addresses


def _headers(etag: str | None, modified: str | None) -> dict[str, str]:
    headers = {
        "User-Agent": f"MarketFlow/{__version__} RSS",
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
        "Accept-Encoding": "identity",
        "Connection": "close",
    }
    if etag and _ETAG.fullmatch(etag):
        headers["If-None-Match"] = etag
    if modified and _DATE.fullmatch(modified):
        headers["If-Modified-Since"] = modified
    return headers


def _read(response: HTTPResponse, headers: dict[str, str]) -> Downloaded:
    cached = "If-None-Match" in headers or "If-Modified-Since" in headers
    if response.status == 304 and cached:
        return Downloaded(None, headers.get("If-None-Match"), headers.get("If-Modified-Since"))
    if 300 <= response.status < 400:
        raise FeedError("订阅源返回跳转或异常缓存响应，请填写最终订阅地址。")
    if response.status != 200:
        raise FeedError(f"订阅源返回 HTTP {response.status}，请检查地址或稍后再试。")
    if response.getheader("Content-Encoding", "identity").lower() != "identity":
        raise FeedError("订阅源只返回压缩内容，请换用提供原始 XML 的订阅源。")
    if response.length is not None and response.length > MAX_BYTES:
        raise FeedError(_LARGE)
    body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise FeedError(_LARGE)
    if response.length:
        raise FeedError("订阅源返回的内容不完整。")
    etag = response.getheader("ETag", "")
    modified = response.getheader("Last-Modified", "")
    return Downloaded(
        body,
        etag if _ETAG.fullmatch(etag) else None,
        modified if _DATE.fullmatch(modified) else None,
    )


def _remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise FeedError(_LATE)
    return remaining


def _interrupt(sock: ssl.SSLSocket):
    # Socket timeouts alone can't bound a peer trickling bytes before each timeout.
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


def fetch(url: str, etag: str | None, modified: str | None) -> Downloaded:
    parts = urlsplit(validate_url(url))
    host = parts.hostname
    target = urlunsplit(("", "", parts.path, parts.query, ""))
    headers = _headers(etag, modified)
    deadline = monotonic() + TIMEOUT
    try:
        addresses = _resolve(host)
        context = ssl.create_default_context()
        for family, kind, protocol, _, address in addresses[:4]:
            with socket.socket(family, kind, protocol) as raw:
                raw.settimeout(min(4, _remaining(deadline)))
                try:
                    raw.connect(address)  # Numeric sockaddr, not a second hostname lookup.
                except OSError:
                    continue
                raw.settimeout(_remaining(deadline))
                with context.wrap_socket(raw, server_hostname=host) as tls:
                    conn = HTTPSConnection(host, context=context)
                    conn.auto_open = False
                    conn.sock = tls
                    timer = Timer(_remaining(deadline), _interrupt, args=(tls,))
                    timer.daemon = True
                    timer.start()
                    try:
                        conn.request("GET", target, headers=headers)
                        with conn.getresponse() as response:
                            result = _read(response, headers)
                            _remaining(deadline)
                            return result
                    finally:
                        timer.cancel()
                        conn.close()
        raise FeedError("无法连接订阅源，请检查地址和网络连接。")
    except ssl.SSLCertVerificationError:
        raise FeedError("订阅源 HTTPS 证书验证失败。") from None
    except TimeoutError:
        raise FeedError(_LATE) from None
    except OSError, HTTPException, ValueError:
        _remaining(deadline)
        raise FeedError("无法读取订阅源，请检查地址和网络连接。") from None
