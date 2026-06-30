"""Site-wide checks executed once: robots.txt and sitemap.xml."""

from __future__ import annotations

from urllib.parse import urlparse

from ..models import Category, Issue, PageResult, Severity


async def run(request, start_url: str, result: PageResult, config) -> None:
    parsed = urlparse(start_url)
    origin = "{}://{}".format(parsed.scheme, parsed.netloc)

    # robots.txt
    robots_url = origin + "/robots.txt"
    sitemap_in_robots = []
    try:
        resp = await request.get(robots_url, timeout=config.request_timeout_ms)
        if resp.status >= 400:
            result.add(Issue(
                Category.SEO_ACCESSIBILITY, robots_url,
                "robots.txt missing (HTTP {}).".format(resp.status),
                Severity.LOW))
        else:
            body = await resp.text()
            if not body.strip():
                result.add(Issue(
                    Category.SEO_ACCESSIBILITY, robots_url,
                    "robots.txt is empty.", Severity.LOW))
            for line in body.splitlines():
                if line.lower().startswith("sitemap:"):
                    sitemap_in_robots.append(line.split(":", 1)[1].strip())
    except Exception as exc:
        result.add(Issue(
            Category.SEO_ACCESSIBILITY, robots_url,
            "robots.txt could not be fetched ({}).".format(str(exc).splitlines()[0][:80]),
            Severity.LOW))

    # sitemap.xml (default location, plus any declared in robots.txt)
    candidates = [origin + "/sitemap.xml"] + sitemap_in_robots
    seen = set()
    found_valid = False
    for sm in candidates:
        if sm in seen:
            continue
        seen.add(sm)
        try:
            resp = await request.get(sm, timeout=config.request_timeout_ms)
            if resp.status >= 400:
                if sm == origin + "/sitemap.xml":
                    result.add(Issue(
                        Category.SEO_ACCESSIBILITY, sm,
                        "sitemap.xml missing (HTTP {}).".format(resp.status),
                        Severity.LOW))
                continue
            body = (await resp.text()).strip()
            if "<urlset" not in body and "<sitemapindex" not in body:
                result.add(Issue(
                    Category.SEO_ACCESSIBILITY, sm,
                    "sitemap.xml is malformed (no <urlset>/<sitemapindex> root).",
                    Severity.LOW))
            else:
                found_valid = True
        except Exception as exc:
            result.add(Issue(
                Category.SEO_ACCESSIBILITY, sm,
                "sitemap could not be fetched ({}).".format(str(exc).splitlines()[0][:80]),
                Severity.LOW))

    return found_valid
