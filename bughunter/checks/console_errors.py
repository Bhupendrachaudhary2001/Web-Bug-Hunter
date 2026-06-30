"""Report JavaScript console errors/warnings captured during page load."""

from __future__ import annotations

from ..models import Category, Issue, PageResult, Severity


def _dedupe(messages):
    seen = {}
    for m in messages:
        key = (m["type"], m["text"][:200])
        seen.setdefault(key, m)
    return list(seen.values())


async def run(page, result: PageResult, config, ctx) -> None:
    """ctx.console holds messages captured since the page started loading."""
    url = result.url
    messages = _dedupe(ctx.console)

    errors = [m for m in messages if m["type"] in ("error", "pageerror")]
    warnings = [m for m in messages if m["type"] == "warning"]

    for m in errors:
        result.add(Issue(
            Category.CONSOLE_ERRORS, url,
            "Console error: {}".format(m["text"][:300]),
            Severity.MEDIUM,
            repro_steps="Captured on page load{}.".format(
                " (" + m["phase"] + ")" if m.get("phase") else "")))

    if warnings:
        sample = warnings[0]["text"][:200]
        result.add(Issue(
            Category.CONSOLE_ERRORS, url,
            "{} console warning(s) on load. e.g. {}".format(len(warnings), sample),
            Severity.LOW))
