"""Downloads the article behind a link, without letting links reach our own network."""

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

MAX_BYTES = 2_000_000
MAX_TEXT = 8_000
MAX_REDIRECTS = 3
HEADERS = {"User-Agent": "MedVerify/1.0", "Accept": "text/html,text/plain", "Accept-Language": "en"}


class FetchError(Exception):
    pass


def _require_public(address: str) -> None:
    ip = ipaddress.ip_address(address)
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if not ip.is_global or ip.is_multicast:
        raise FetchError("This link leads to a private address.")


def _check_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("Only http and https links are supported.")
    try:
        addresses = socket.getaddrinfo(parts.hostname, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as error:
        raise FetchError("This website could not be found.") from error
    for address in addresses:
        _require_public(address[4][0])


def _download(url: str) -> tuple[bytes, str]:
    with requests.Session() as http:
        http.trust_env = False
        for _ in range(MAX_REDIRECTS + 1):
            _check_url(url)
            with http.get(url, headers=HEADERS, timeout=10, stream=True, allow_redirects=False) as response:
                # The name could lead somewhere else by now, so check the address we really reached.
                connection = getattr(response.raw, "_connection", None)
                if connection is not None and connection.sock is not None:
                    _require_public(connection.sock.getpeername()[0])
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if "html" not in content_type and "text/plain" not in content_type:
                    raise FetchError("This link is not a web page.")
                content = b""
                for chunk in response.iter_content(65_536):
                    content += chunk
                    if len(content) >= MAX_BYTES:
                        break
                return content, url
    raise FetchError("This link redirects too many times.")


def fetch_article(url: str) -> tuple[str, str]:
    """Returns the article's text and the host it finally came from."""
    try:
        content, final_url = _download(url)
    except requests.RequestException as error:
        raise FetchError("This link could not be opened. Paste the text instead.") from error
    soup = BeautifulSoup(content, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "form"]):
        tag.decompose()
    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all(["p", "li"])]
    text = " ".join(p for p in paragraphs if len(p) > 50) or soup.get_text(" ", strip=True)
    if not text:
        raise FetchError("No readable text was found at this link. Paste the text instead.")
    return text[:MAX_TEXT], urlsplit(final_url).hostname or ""
