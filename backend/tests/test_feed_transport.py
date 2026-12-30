"""Exercise HTTP request/response handling with local stand-ins for DNS and TLS."""

import io
import socket
import ssl
from unittest.mock import MagicMock

import pytest

from app.feeds import transport
from app.feeds.transport import Downloaded, FeedError, fetch, validate_url

URL = "https://news.example.org/rss?feed=atom"
MODIFIED = "Mon, 31 Aug 2026 19:00:00 GMT"
PUBLIC = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))


def test_canonical_url_without_network_lookup(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Adding a subscription must not resolve the host")

    monkeypatch.setattr(socket, "getaddrinfo", unexpected)
    assert validate_url("HTTPS://NEWS.Example.Org:443/rss?feed=atom") == URL
    assert validate_url("https://news.example.org") == "https://news.example.org/"
    assert validate_url("https://例子.测试/动态") == (
        "https://xn--fsqu00a.xn--0zwm56d/%E5%8A%A8%E6%80%81"
    )
    assert validate_url("https://[2606:4700:4700::1111]/") == "https://[2606:4700:4700::1111]/"


def test_no_private_reserved_or_ambiguous_addresses():
    for host in (
        "localhost",
        "app.local",
        "test.internal",
        "site.onion",
        "test.home.arpa",
        "test.lan",
        "router",
        "router.localhost",
        "127.0.0.1",
        "127.1",
        "0177.0.0.1",
        "2130706433",
        "0x7f000001",
        "0x7f.0.0.1",
        "0.0.0.0",
        "10.0.0.1",
        "100.64.0.1",
        "169.254.169.254",
        "192.168.1.20",
        "192.0.2.10",
        "172.16.0.1",
        "224.0.0.1",
        "[::]",
        "[::1]",
        "[::ffff:127.0.0.1]",
        "[fc00::1]",
        "[fe80::a%25en0]",
        "[ff02::1]",
        "[64:ff9b::7f00:1]",
        "[2002:7f00:1::1]",
        "[2001:db8::1]",
    ):
        with pytest.raises(FeedError):
            validate_url(f"https://{host}/rss")


def test_rejects_credentials_unsafe_paths_and_nonstandard_origins():
    for invalid in (
        "ftp://site.example/rss",
        "http://site.example/rss",
        "file:///demo",
        "https:///path",
        "https://user:secret@site.example/",
        "https://@site.example",
        "https://a..net/",
        "https://site.example:8000/",
        "https://site.example:bad/",
        "https://site.example:/",
        "https://site.example/x\nfoo",
        "https://site.example/%0d%0Ax",
        "https://site.example/a b",
        "https://site.example/a\\b",
        "https://site.example/abc#secret",
        "https://site.example/%G1",
        URL + "&api_key=secret",
        URL + "&AccessToken=secret",
        URL + "&%74oken=secret",
        URL + "&%2574oken=secret",
        URL + "&session=secret",
        URL + "&X-Amz-Signature=secret",
        "https://site.example/token/secret",
        "https://site.example/" + "a" * 500,
    ):
        with pytest.raises(FeedError) as error:
            validate_url(invalid)
        assert "secret" not in str(error.value)


@pytest.fixture
def network(monkeypatch):
    # Keep the standard library's real HTTPSConnection, header parsing, and body reader.
    fake = MagicMock()
    fake.AF_INET = socket.AF_INET
    fake.AF_INET6 = socket.AF_INET6
    fake.SOCK_STREAM = socket.SOCK_STREAM
    fake.getaddrinfo.return_value = [PUBLIC]
    fake.socket.return_value.__enter__.return_value = fake.raw
    fake.wrap_socket.return_value.__enter__.return_value = fake.tls
    monkeypatch.setattr(transport, "socket", fake)
    monkeypatch.setattr(ssl, "create_default_context", lambda: fake)
    monkeypatch.setenv("HTTPS_PROXY", "http://user:secret@proxy.example.org")
    return fake


def request_bytes(network):
    return b"".join(call.args[0] for call in network.tls.sendall.call_args_list)


def test_only_validated_ip_contacted_and_tls_uses_real_hostname(network):
    network.tls.makefile.return_value = io.BytesIO(
        f'HTTP/1.1 200 OK\r\nETag: "abc"\r\nLast-Modified: {MODIFIED}\r\n'.encode()
        + b"Content-length: 6\r\nSet-Cookie: secret\r\n\r\n<rss/>"
    )
    assert fetch(URL, None, None) == Downloaded(b"<rss/>", '"abc"', MODIFIED)
    network.getaddrinfo.assert_called_once_with("news.example.org", 443, type=socket.SOCK_STREAM)
    network.raw.connect.assert_called_once_with(PUBLIC[-1])
    network.wrap_socket.assert_called_once_with(network.raw, server_hostname="news.example.org")
    request = request_bytes(network)
    assert request.startswith(b"GET /rss?feed=atom HTTP/1.1\r\nHost: news.example.org\r\n")
    assert b"Authorization" not in request and b"Cookie" not in request and b"secret" not in request


def test_recheck_dns_every_time_and_block_mixed_answers_before_connect(network):
    network.tls.makefile.return_value = io.BytesIO(b"HTTP/1.1 200 OK\r\n\r\nok")
    assert fetch(URL, None, None).body == b"ok"
    network.getaddrinfo.return_value = [PUBLIC, (*PUBLIC[:-1], ("10.0.0.1", 443))]
    with pytest.raises(FeedError, match="内网"):
        fetch(URL, None, None)
    assert network.getaddrinfo.call_count == 2
    assert network.raw.connect.call_count == 1


def test_only_resend_known_cache_headers(network):
    network.tls.makefile.return_value = io.BytesIO(b"HTTP/1.1 304 Not Modified\r\n\r\n")
    assert fetch(URL, 'W/"123"', MODIFIED) == Downloaded(None, 'W/"123"', MODIFIED)
    request = request_bytes(network)
    assert b'If-None-Match: W/"123"\r\n' in request
    assert b"If-Modified-Since: " + MODIFIED.encode() in request
    network.tls.makefile.return_value = io.BytesIO(
        b"HTTP/1.1 200 OK\r\nETag: invalid\r\nLast-Modified: unknown\r\n\r\ntest"
    )
    result = fetch(URL, '"abc"\r\nCookie: secret', MODIFIED + "\r\nX-Auth: secret")
    assert result == Downloaded(b"test", None, None)
    assert b"secret" not in request_bytes(network)


def test_refuse_redirect_error_body_and_truncated_or_oversize_data(network):
    for raw in (
        b"302 Found\r\nLocation: https://secret.example\r\n\r\n",
        b"304 Not Modified\r\n\r\n",
        b"401 Unauthorized\r\n\r\nsecret",
        b"500 Server Error\r\n\r\nsecret",
        b"200 OK\r\nContent-Encoding: gzip\r\n\r\nsecret",
        b"200 OK\r\nContent-Length: 8000000\r\n\r\n",
        b"200 OK\r\nContent-Length: 7\r\n\r\nsecret",
        b"200 OK\r\n\r\n" + (b"a" * (transport.MAX_BYTES + 1)),
    ):
        network.tls.makefile.return_value = io.BytesIO(b"HTTP/1.1 " + raw)
        network.getaddrinfo.reset_mock()
        with pytest.raises(FeedError) as error:
            fetch(URL, None, None)
        assert "secret" not in str(error.value)
        assert network.getaddrinfo.call_count == 1


def test_certificate_failure_timeout_and_dns_errors_are_safe(network):
    for error in (ssl.SSLCertVerificationError("secret"), TimeoutError("secret")):
        network.wrap_socket.side_effect = error
        with pytest.raises(FeedError) as caught:
            fetch(URL, None, None)
        assert "secret" not in str(caught.value)
    network.getaddrinfo.side_effect = socket.gaierror("secret")
    with pytest.raises(FeedError, match="解析"):
        fetch(URL, None, None)
    network.tls.sendall.assert_not_called()
