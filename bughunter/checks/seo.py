"""SEO / accessibility basics: titles, meta, alt text, headings."""

from __future__ import annotations

from ..models import Category, Issue, PageResult, Severity

# Returns a dict describing the document's SEO/a11y relevant state.
_SEO_JS = r"""
() => {
  const title = (document.title || '').trim();
  const metaDesc = document.querySelector('meta[name="description"]');
  const description = metaDesc ? (metaDesc.getAttribute('content') || '').trim() : null;

  const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6'))
    .map(h => ({ level: parseInt(h.tagName.substring(1), 10),
                 text: (h.textContent || '').trim().slice(0, 60) }));

  // Form controls lacking an accessible label.
  const labelable = Array.from(document.querySelectorAll('input, textarea, select'))
    .filter(el => {
      const t = (el.type || '').toLowerCase();
      return !['hidden', 'submit', 'button', 'reset', 'image'].includes(t);
    });
  const hasName = (el) => {
    if (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') ||
        el.getAttribute('title')) return true;
    if (el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]'))
      return true;
    if (el.closest('label')) return true;
    return false;
  };
  const unlabeled = labelable.filter(el => !hasName(el))
    .map(el => el.name || el.id || ('<' + el.tagName.toLowerCase() + '>'))
    .slice(0, 15);

  const imgs = Array.from(document.querySelectorAll('img'));
  const imgsMissingAlt = imgs.filter(img => {
    // Decorative images may legitimately have alt="" ; flag only when missing.
    return !img.hasAttribute('alt');
  }).map(img => {
    const s = img.getAttribute('src');
    return (s && s.trim()) ? s : '(empty/no src)';
  }).slice(0, 25);

  return {
    title,
    description,
    headings,
    imgCount: imgs.length,
    imgsMissingAlt,
    unlabeled,
    lang: document.documentElement.getAttribute('lang') || null,
  };
}
"""


async def run(page, result: PageResult, config, ctx) -> None:
    try:
        data = await page.evaluate(_SEO_JS)
    except Exception as exc:  # pragma: no cover - defensive
        return

    url = result.url

    if not data.get("title"):
        result.add(Issue(Category.SEO_ACCESSIBILITY, url,
                         "Missing or empty <title> tag.", Severity.MEDIUM,
                         repro_steps="Inspect <head>; no non-empty <title> present."))

    if not data.get("description"):
        result.add(Issue(Category.SEO_ACCESSIBILITY, url,
                         "Missing meta description.", Severity.LOW,
                         repro_steps='No <meta name="description"> with content.'))

    if not data.get("lang"):
        result.add(Issue(Category.SEO_ACCESSIBILITY, url,
                         "Missing lang attribute on <html> (screen-reader impact).",
                         Severity.LOW))

    # Heading hierarchy.
    headings = data.get("headings") or []
    h1s = [h for h in headings if h["level"] == 1]
    if not h1s:
        result.add(Issue(Category.SEO_ACCESSIBILITY, url,
                         "No H1 heading on the page.", Severity.MEDIUM))
    elif len(h1s) > 1:
        result.add(Issue(Category.SEO_ACCESSIBILITY, url,
                         "Multiple H1 headings found ({}).".format(len(h1s)),
                         Severity.LOW))

    prev = 0
    for h in headings:
        lvl = h["level"]
        if prev and lvl > prev + 1:
            result.add(Issue(
                Category.SEO_ACCESSIBILITY, url,
                "Skipped heading level: H{} follows H{} (\"{}\").".format(
                    lvl, prev, h["text"]),
                Severity.LOW,
                repro_steps="Heading order jumps more than one level."))
        prev = lvl

    # Form controls without an accessible label.
    unlabeled = data.get("unlabeled") or []
    if unlabeled:
        sample = ", ".join(unlabeled[:5])
        result.add(Issue(
            Category.SEO_ACCESSIBILITY, url,
            "{} form control(s) without an accessible label.".format(len(unlabeled)),
            Severity.MEDIUM,
            repro_steps="Controls lacking <label>/aria-label/title: {}".format(sample)))

    # Missing alt text.
    missing = data.get("imgsMissingAlt") or []
    if missing:
        sample = ", ".join(missing[:5])
        sev = Severity.MEDIUM if len(missing) > 3 else Severity.LOW
        result.add(Issue(
            Category.SEO_ACCESSIBILITY, url,
            "{} image(s) missing an alt attribute.".format(len(missing)),
            sev,
            repro_steps="Images without alt: {}".format(sample)))
