"""Page load timing and render-blocking resource detection."""

from __future__ import annotations

from ..models import Category, Issue, PageResult, Severity

_PERF_JS = r"""
() => {
  const nav = performance.getEntriesByType('navigation')[0];
  let loadMs = null, domContentLoaded = null, ttfb = null;
  if (nav) {
    loadMs = nav.loadEventEnd ? (nav.loadEventEnd - nav.startTime) : null;
    domContentLoaded = nav.domContentLoadedEventEnd
      ? (nav.domContentLoadedEventEnd - nav.startTime) : null;
    ttfb = nav.responseStart ? (nav.responseStart - nav.startTime) : null;
  }

  // Render-blocking heuristic: stylesheets without a non-render-blocking media,
  // and head scripts without async/defer.
  const blockingCss = Array.from(document.querySelectorAll('head link[rel="stylesheet"]'))
    .filter(l => {
      const m = (l.media || '').toLowerCase();
      return !m || m === 'all' || m === 'screen';
    }).length;

  const blockingJs = Array.from(document.querySelectorAll('head script[src]'))
    .filter(s => !s.async && !s.defer).length;

  return { loadMs, domContentLoaded, ttfb, blockingCss, blockingJs };
}
"""


async def run(page, result: PageResult, config, ctx) -> None:
    url = result.url
    try:
        perf = await page.evaluate(_PERF_JS)
    except Exception:
        perf = {}

    # Prefer the browser's own loadEventEnd; fall back to wall-clock from nav.
    load_ms = perf.get("loadMs") or result.load_time_ms
    if load_ms:
        result.load_time_ms = load_ms

    threshold_ms = config.slow_page_threshold_s * 1000.0
    if load_ms and load_ms > threshold_ms:
        sev = Severity.HIGH if load_ms > threshold_ms * 2 else Severity.MEDIUM
        result.add(Issue(
            Category.PERFORMANCE, url,
            "Slow page load: {:.0f} ms (threshold {:.0f} ms).".format(
                load_ms, threshold_ms),
            sev,
            repro_steps="Measured via Navigation Timing loadEventEnd."))

    blocking_css = perf.get("blockingCss") or 0
    blocking_js = perf.get("blockingJs") or 0
    if blocking_js or blocking_css >= 4:
        parts = []
        if blocking_css:
            parts.append("{} render-blocking stylesheet(s)".format(blocking_css))
        if blocking_js:
            parts.append("{} render-blocking head script(s)".format(blocking_js))
        result.add(Issue(
            Category.PERFORMANCE, url,
            "Render-blocking resources: {}.".format(", ".join(parts)),
            Severity.LOW,
            repro_steps="Head <script> without async/defer or blocking CSS.")
        )
