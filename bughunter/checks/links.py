"""Broken links and assets: 404/timeouts, broken images, broken CSS/JS."""

from __future__ import annotations

import asyncio

from ..models import Category, Issue, PageResult, Severity
from ..urls import is_http

# Collect link & asset URLs plus client-side broken-image detection.
_COLLECT_JS = r"""
() => {
  const abs = (u) => { try { return new URL(u, document.baseURI).href; } catch (e) { return null; } };

  const anchors = Array.from(document.querySelectorAll('a[href]'))
    .map(a => abs(a.getAttribute('href')))
    .filter(Boolean)
    .filter(u => u.startsWith('http'));

  const images = Array.from(document.querySelectorAll('img'));
  const brokenImages = [];
  const imageUrls = [];
  for (const img of images) {
    const src = img.getAttribute('src');
    if (!src || !src.trim()) {
      brokenImages.push({ reason: 'missing src', src: '(none)',
                          alt: img.getAttribute('alt') || '' });
      continue;
    }
    const u = abs(src);
    if (u && u.startsWith('http')) imageUrls.push(u);
    // naturalWidth === 0 after load => failed to render.
    if (img.complete && img.naturalWidth === 0) {
      brokenImages.push({ reason: 'failed to load', src: u || src,
                          alt: img.getAttribute('alt') || '' });
    }
  }

  const css = Array.from(document.querySelectorAll('link[rel="stylesheet"][href]'))
    .map(l => abs(l.getAttribute('href'))).filter(Boolean).filter(u => u.startsWith('http'));
  const js = Array.from(document.querySelectorAll('script[src]'))
    .map(s => abs(s.getAttribute('src'))).filter(Boolean).filter(u => u.startsWith('http'));

  return {
    anchors: Array.from(new Set(anchors)),
    imageUrls: Array.from(new Set(imageUrls)),
    css: Array.from(new Set(css)),
    js: Array.from(new Set(js)),
    brokenImages,
  };
}
"""


async def _check_url(request, url, timeout_ms):
    """Return (ok, status_or_none, error_or_none). Tries HEAD then GET."""
    try:
        resp = await request.head(url, timeout=timeout_ms, max_redirects=5)
        status = resp.status
        if status == 405 or status == 501 or status >= 400:
            # Some servers reject HEAD; confirm with a GET before flagging.
            resp = await request.get(url, timeout=timeout_ms, max_redirects=5)
            status = resp.status
        return (status < 400, status, None)
    except Exception as exc:
        try:
            resp = await request.get(url, timeout=timeout_ms, max_redirects=5)
            return (resp.status < 400, resp.status, None)
        except Exception as exc2:
            return (False, None, str(exc2).splitlines()[0][:120])


async def _check_many(request, urls, timeout_ms, concurrency):
    """Check many URLs concurrently. Returns {url: (ok, status, err)}."""
    sem = asyncio.Semaphore(max(1, concurrency))

    async def _one(u):
        async with sem:
            return u, await _check_url(request, u, timeout_ms)

    results = await asyncio.gather(*[_one(u) for u in urls])
    return dict(results)


async def run(page, result: PageResult, config, ctx) -> None:
    url = result.url
    try:
        data = await page.evaluate(_COLLECT_JS)
    except Exception:
        return

    request = page.context.request

    # Track URLs already reported as broken on THIS page to avoid duplicates
    # (the network listener and the active probe otherwise overlap).
    reported = set()

    # 1) Assets that failed during the actual page load (from network listener).
    #    Dedupe by URL, preferring an entry that carries an HTTP status code.
    net = {}
    for fr in ctx.failed_responses:
        u = fr.get("url")
        if not u:
            continue
        if u not in net or (fr.get("status") and not net[u].get("status")):
            net[u] = fr

    for fr in net.values():
        kind = fr.get("resourceType", "resource")
        u = fr["url"]
        reason = fr.get("status") or fr.get("error") or "failed"
        if kind in ("stylesheet", "script", "image", "font", "media"):
            reported.add(u)
            sev = Severity.HIGH if kind in ("stylesheet", "script") else Severity.MEDIUM
            result.add(Issue(
                Category.BROKEN_LINKS, url,
                "Broken {} ({}): {}".format(kind, reason, u),
                sev,
                repro_steps="Failed network request during page load."))

    # 2) Broken images detected client-side (missing src, or failed render not
    #    already captured at the network level).
    for bi in data.get("brokenImages", [])[:25]:
        src = bi["src"]
        if src in reported:
            continue
        reported.add(src)
        result.add(Issue(
            Category.BROKEN_LINKS, url,
            "Broken image ({}): {}".format(bi["reason"], src),
            Severity.MEDIUM,
            repro_steps="Image alt='{}' did not render.".format(bi["alt"])))

    # 3) Actively probe CSS/JS references not already flagged (e.g. served via a
    #    redirect chain or only broken under HEAD/GET). Checked concurrently.
    css_set = set(data.get("css", []))
    asset_targets = []
    for asset_url in (data.get("css", []) + data.get("js", []))[:config.max_link_checks_per_page]:
        if asset_url in reported or asset_url in ctx.checked_urls:
            continue
        ctx.checked_urls.add(asset_url)
        asset_targets.append(asset_url)

    if asset_targets:
        outcomes = await _check_many(
            request, asset_targets, config.request_timeout_ms,
            config.link_check_concurrency)
        for asset_url in asset_targets:
            ok, status, err = outcomes[asset_url]
            if not ok:
                reported.add(asset_url)
                kind = "CSS" if asset_url in css_set else "JS"
                result.add(Issue(
                    Category.BROKEN_LINKS, url,
                    "Broken {} reference ({}): {}".format(kind, status or err, asset_url),
                    Severity.HIGH,
                    repro_steps="Resource returned {}.".format(status or err)))

    # 4) Probe anchor links (internal + external) for 404/timeouts, concurrently.
    budget = config.max_link_checks_per_page
    link_targets = []
    for link in data.get("anchors", []):
        if len(link_targets) >= budget:
            break
        if not is_http(link) or link in reported:
            continue
        if link in ctx.checked_urls:
            # Already probed on an earlier page; reuse the cached verdict.
            if link in ctx.broken_urls:
                result.add(Issue(
                    Category.BROKEN_LINKS, url,
                    "Broken link ({}): {}".format(ctx.broken_urls[link], link),
                    Severity.MEDIUM,
                    repro_steps="Link target previously confirmed broken."))
            continue
        ctx.checked_urls.add(link)
        link_targets.append(link)

    if link_targets:
        outcomes = await _check_many(
            request, link_targets, config.request_timeout_ms,
            config.link_check_concurrency)
        for link in link_targets:
            ok, status, err = outcomes[link]
            if not ok:
                reason = status or err or "timeout"
                ctx.broken_urls[link] = reason
                result.add(Issue(
                    Category.BROKEN_LINKS, url,
                    "Broken link ({}): {}".format(reason, link),
                    Severity.MEDIUM,
                    repro_steps="Click link; target returns {}.".format(reason)))
