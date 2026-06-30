"""Same-domain BFS crawler orchestrating all per-page checks."""

from __future__ import annotations

import asyncio
import sys
import time
from collections import deque
from typing import Deque, Set, Tuple
from urllib import robotparser
from urllib.parse import urlparse

from playwright.async_api import async_playwright

from .checks import (console_errors, forms, interactions, links, performance,
                     responsive, seo, site)
from .config import Config
from .context import RunContext
from .models import CrawlReport, PageResult
from .urls import normalize, registrable_domain, same_domain

# File extensions we never try to render as HTML pages.
_SKIP_EXT = (
    ".pdf", ".zip", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".ico",
    ".css", ".js", ".json", ".xml", ".mp4", ".mp3", ".avi", ".mov", ".woff",
    ".woff2", ".ttf", ".eot", ".csv", ".doc", ".docx", ".xls", ".xlsx", ".rss",
)

# Heuristic auth/admin path fragments we must not crawl.
_AUTH_HINTS = (
    "/login", "/signin", "/sign-in", "/admin", "/wp-admin", "/account",
    "/logout", "/signout", "/sign-out", "/dashboard", "/cart/checkout",
)


def _looks_authy(url: str) -> bool:
    low = url.lower()
    return any(h in low for h in _AUTH_HINTS)


def _is_pageish(url: str) -> bool:
    path = urlparse(url).path.lower()
    return not path.endswith(_SKIP_EXT)


def _log(config, msg: str) -> None:
    if config.verbose:
        print(msg, file=sys.stderr, flush=True)


# Product token used to match robots.txt user-agent groups.
_ROBOTS_UA = "WebBugHunter"


async def _load_robots(request, origin: str, timeout_ms: int):
    """Fetch and parse robots.txt. Returns a RobotFileParser or None."""
    rp = robotparser.RobotFileParser()
    try:
        resp = await request.get(origin + "/robots.txt", timeout=timeout_ms)
        if resp.status >= 400:
            return None
        body = await resp.text()
        rp.parse(body.splitlines())
        return rp
    except Exception:
        return None


async def crawl(config: Config) -> Tuple[CrawlReport, RunContext]:
    start = normalize(config.start_url)
    domain = registrable_domain(urlparse(start).netloc)
    report = CrawlReport(start_url=start, domain=domain)
    ctx = RunContext(config.output_dir)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=config.headless)
        context = await browser.new_context(
            user_agent=config.user_agent,
            viewport={"width": 1440, "height": 900},
            ignore_https_errors=True,
        )
        context.set_default_navigation_timeout(config.nav_timeout_ms)
        page = await context.new_page()

        # Wire global listeners once; they append to ctx (reset per page).
        def _on_console(msg):
            try:
                if msg.type in ("error", "warning"):
                    ctx.console.append({"type": msg.type, "text": msg.text, "phase": "console"})
            except Exception:
                pass

        def _on_pageerror(err):
            ctx.console.append({"type": "pageerror", "text": str(err), "phase": "uncaught"})

        def _on_response(resp):
            try:
                if resp.status >= 400:
                    ctx.failed_responses.append({
                        "url": resp.url, "status": resp.status,
                        "resourceType": resp.request.resource_type,
                    })
            except Exception:
                pass

        def _on_requestfailed(req):
            try:
                ctx.failed_responses.append({
                    "url": req.url, "error": (req.failure or "failed"),
                    "resourceType": req.resource_type,
                })
            except Exception:
                pass

        page.on("console", _on_console)
        page.on("pageerror", _on_pageerror)
        page.on("response", _on_response)
        page.on("requestfailed", _on_requestfailed)

        # Site-level checks (robots.txt / sitemap.xml) run once. depth=-1 marks
        # this as a synthetic entry that is excluded from the page count.
        site_result = PageResult(url="(site-level: robots.txt / sitemap.xml)", depth=-1)
        try:
            await site.run(context.request, start, site_result, config)
        except Exception:
            pass

        # Load robots.txt for crawl politeness (disallow rules + crawl-delay).
        origin = "{}://{}".format(urlparse(start).scheme, urlparse(start).netloc)
        robots = None
        crawl_delay = max(0.0, config.crawl_delay_s)
        if config.respect_robots:
            robots = await _load_robots(context.request, origin, config.request_timeout_ms)
            if robots is not None:
                try:
                    rd = robots.crawl_delay(_ROBOTS_UA)
                    if rd:
                        crawl_delay = max(crawl_delay, float(rd))
                except Exception:
                    pass
                _log(config, "robots.txt loaded; honoring disallow rules"
                     + (" (crawl-delay {:.1f}s)".format(crawl_delay) if crawl_delay else ""))

        queue: Deque[Tuple[str, int]] = deque([(start, 0)])
        seen: Set[str] = {start}

        while queue and len(report.pages) < config.max_pages:
            url, depth = queue.popleft()

            if _looks_authy(url):
                report.skipped[url] = "auth/admin area (out of scope)"
                _log(config, "  [d{}] SKIP   {}  (auth/admin)".format(depth, url))
                continue
            if not _is_pageish(url):
                continue
            if robots is not None and not robots.can_fetch(_ROBOTS_UA, url):
                report.skipped[url] = "disallowed by robots.txt"
                _log(config, "  [d{}] SKIP   {}  (robots.txt)".format(depth, url))
                continue

            if crawl_delay and report.pages:
                await asyncio.sleep(crawl_delay)

            result = PageResult(url=url, depth=depth)
            ctx.reset_page()

            t0 = time.time()
            try:
                resp = await page.goto(url, wait_until="load")
                result.status = resp.status if resp else None
            except Exception as exc:
                result.error = str(exc).splitlines()[0][:160]
                result.load_time_ms = (time.time() - t0) * 1000.0
                report.pages.append(result)
                _log(config, "  [d{}] ERROR  {}  ({})".format(
                    depth, url, result.error))
                continue
            result.load_time_ms = (time.time() - t0) * 1000.0

            # Settle network for late assets / JS errors.
            try:
                await page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass

            try:
                result.title = await page.title()
            except Exception:
                pass

            # Don't run full QA checks on error pages (they were already flagged
            # as broken links); just record them in the appendix.
            if result.status is not None and result.status >= 400:
                report.pages.append(result)
                _log(config, "  [d{}] {}   {}  (broken page)".format(
                    depth, result.status, url))
                continue

            # Run per-page checks. Order matters: responsive mutates the viewport
            # and restores it; run link/form checks first.
            for check in (seo.run, console_errors.run, performance.run,
                          links.run, forms.run, interactions.run, responsive.run):
                try:
                    await check(page, result, config, ctx)
                except Exception as exc:
                    ctx.note_limitation(
                        "Check {} failed on {}: {}".format(
                            getattr(check, "__module__", "?"), url,
                            str(exc).splitlines()[0][:100]))

            report.pages.append(result)
            _log(config, "  [d{}] {}   {:>5.0f}ms  {:>2} issues  {}".format(
                depth, result.status or "?", result.load_time_ms or 0,
                len(result.issues), url))

            # Enqueue same-domain links for further crawling.
            if depth < config.max_depth:
                try:
                    hrefs = await page.eval_on_selector_all(
                        "a[href]",
                        "els => els.map(e => e.href).filter(h => h && h.startsWith('http'))")
                except Exception:
                    hrefs = []
                for href in hrefs:
                    nu = normalize(href)
                    if nu in seen:
                        continue
                    if not same_domain(nu, domain):
                        continue
                    if not _is_pageish(nu):
                        continue
                    seen.add(nu)
                    queue.append((nu, depth + 1))

        # Fold site-level findings into the report as a synthetic page entry.
        if site_result.issues:
            report.pages.insert(0, site_result)

        report.skipped.update(ctx.skips)
        _log(config, "Crawl complete: {} page(s), {} issue(s) found.".format(
            len([p for p in report.pages if (p.depth or 0) >= 0]),
            len(report.all_issues)))
        await context.close()
        await browser.close()

    return report, ctx
