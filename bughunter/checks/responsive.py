"""Responsive / cross-device checks at mobile, tablet and desktop widths."""

from __future__ import annotations

from ..models import Category, Issue, PageResult, Severity

# Evaluated after each viewport resize. `mobile` toggles touch-target checks.
_RESPONSIVE_JS = r"""
(mobile) => {
  const vw = window.innerWidth;
  const doc = document.scrollingElement || document.documentElement;
  const horizontalScroll = doc.scrollWidth - vw;

  const all = Array.from(document.body.querySelectorAll('*'));
  const isVisible = (el) => {
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) === 0)
      return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };

  // Elements that extend past the right edge of the viewport.
  const overflowers = [];
  for (const el of all) {
    if (!isVisible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.right > vw + 2 && r.width <= vw + 4 && r.left >= -2) {
      // element itself within page width but pushed off-screen => overflow
    }
    if (r.right > vw + 5) {
      const tag = el.tagName.toLowerCase();
      const text = (el.textContent || '').trim().slice(0, 40);
      overflowers.push({ tag, overflow: Math.round(r.right - vw), text });
      if (overflowers.length >= 12) break;
    }
  }

  // Tiny / unusable touch targets on mobile (< 40px in either dimension).
  let tinyTargets = [];
  if (mobile) {
    const interactive = Array.from(
      document.querySelectorAll('a,button,input[type=submit],input[type=button],[role=button]'));
    for (const el of interactive) {
      if (!isVisible(el)) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 40 || r.height < 30) {
        tinyTargets.push({
          tag: el.tagName.toLowerCase(),
          w: Math.round(r.width), h: Math.round(r.height),
          text: (el.textContent || el.value || '').trim().slice(0, 30),
        });
      }
      if (tinyTargets.length >= 10) break;
    }
  }

  // Cut-off text: single-line elements whose content is clipped.
  const cutOff = [];
  for (const el of all) {
    if (cutOff.length >= 8) break;
    if (!isVisible(el)) continue;
    const s = getComputedStyle(el);
    if (s.overflow === 'hidden' && el.scrollWidth > el.clientWidth + 4 &&
        (el.textContent || '').trim().length > 0 && el.children.length === 0) {
      cutOff.push({ tag: el.tagName.toLowerCase(),
                    text: (el.textContent || '').trim().slice(0, 40) });
    }
  }

  return { vw, horizontalScroll, overflowers, tinyTargets, cutOff };
}
"""


async def run(page, result: PageResult, config, ctx) -> None:
    url = result.url
    original = page.viewport_size or {"width": 1440, "height": 900}

    for vp in config.viewports:
        label = vp["label"]
        is_mobile = vp["width"] <= 480
        try:
            await page.set_viewport_size({"width": vp["width"], "height": vp["height"]})
            await page.wait_for_timeout(350)  # allow reflow / media queries
            data = await page.evaluate(_RESPONSIVE_JS, is_mobile)
        except Exception:
            continue

        screenshot = None
        has_issue = False

        h_scroll = data.get("horizontalScroll") or 0
        if h_scroll > 5:
            has_issue = True
            result.add(Issue(
                Category.RESPONSIVE, url,
                "Horizontal scroll at {} ({}px wide): content overflows by {}px.".format(
                    label, vp["width"], int(h_scroll)),
                Severity.MEDIUM,
                repro_steps="Resize browser to {}px; page scrolls sideways.".format(
                    vp["width"])))

        overflowers = data.get("overflowers") or []
        if overflowers:
            has_issue = True
            sample = "; ".join(
                "<{}> +{}px '{}'".format(o["tag"], o["overflow"], o["text"])
                for o in overflowers[:4])
            result.add(Issue(
                Category.RESPONSIVE, url,
                "{} element(s) overflow the {} viewport.".format(len(overflowers), label),
                Severity.MEDIUM,
                repro_steps="At {}px, off-screen elements: {}".format(vp["width"], sample)))

        tiny = data.get("tinyTargets") or []
        if tiny:
            has_issue = True
            sample = "; ".join(
                "<{}> {}x{}px '{}'".format(t["tag"], t["w"], t["h"], t["text"])
                for t in tiny[:4])
            result.add(Issue(
                Category.RESPONSIVE, url,
                "{} touch target(s) too small on mobile.".format(len(tiny)),
                Severity.LOW,
                repro_steps="At {}px, undersized tap targets: {}".format(vp["width"], sample)))

        cut = data.get("cutOff") or []
        if cut:
            has_issue = True
            sample = "; ".join("<{}> '{}'".format(c["tag"], c["text"]) for c in cut[:4])
            result.add(Issue(
                Category.RESPONSIVE, url,
                "{} element(s) with cut-off text at {}.".format(len(cut), label),
                Severity.LOW,
                repro_steps="At {}px, clipped text: {}".format(vp["width"], sample)))

        if has_issue and config.take_screenshots:
            screenshot = await ctx.screenshot(page, "{}_{}".format(label, vp["width"]))
            # Attach screenshot to the most recent issues for this viewport.
            for issue in reversed(result.issues):
                if issue.category == Category.RESPONSIVE and issue.screenshot is None \
                        and "{}px".format(vp["width"]) in (issue.repro_steps or ""):
                    issue.screenshot = screenshot

    # Restore the original viewport for subsequent checks.
    try:
        await page.set_viewport_size(original)
        await page.wait_for_timeout(150)
    except Exception:
        pass
