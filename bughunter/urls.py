"""URL helpers for same-domain crawling."""

from __future__ import annotations

from urllib.parse import urldefrag, urljoin, urlparse, urlunparse


def normalize(url: str) -> str:
    """Strip fragments and trailing slashes (except root) for dedup."""
    url, _ = urldefrag(url)
    parsed = urlparse(url)
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    # Drop default ports for stable identity.
    netloc = parsed.netloc
    if netloc.endswith(":80"):
        netloc = netloc[:-3]
    elif netloc.endswith(":443"):
        netloc = netloc[:-4]
    return urlunparse((parsed.scheme, netloc, path, "", parsed.query, ""))


def registrable_domain(netloc: str) -> str:
    """Return host without leading 'www.' and without port."""
    host = netloc.split("@")[-1].split(":")[0].lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def same_domain(url: str, base_domain: str) -> bool:
    try:
        host = registrable_domain(urlparse(url).netloc)
    except ValueError:
        return False
    if not host:
        return False
    return host == base_domain or host.endswith("." + base_domain)


def is_http(url: str) -> bool:
    return urlparse(url).scheme in ("http", "https")


def absolutize(base: str, href: str) -> str:
    return urljoin(base, href)
