"""Capture JavaScript console errors triggered by key interactions.

We click a small number of *safe* buttons (explicit type=button or role=button
controls that are not links, not form submits, and not labelled with destructive
words) and record any new console errors. This satisfies the requirement to
check console errors "on key interactions" while avoiding navigation and
destructive side effects.
"""

from __future__ import annotations

from ..models import Category, Issue, PageResult, Severity

# Words that suggest an action we must not trigger automatically.
_UNSAFE_WORDS = (
    "delete", "remove", "logout", "log out", "sign out", "signout",
    "unsubscribe", "buy", "pay", "checkout", "purchase", "order",
    "submit", "send", "confirm", "subscribe", "download", "upload",
    "cancel account", "deactivate",
)

_DESCRIBE_JS = r"""
(el) => {
  const cs = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  const visible = cs.display !== 'none' && cs.visibility !== 'hidden' &&
                  parseFloat(cs.opacity) !== 0 && r.width > 0 && r.height > 0;
  const type = (el.getAttribute('type') || el.type || '').toLowerCase();
  return {
    tag: el.tagName.toLowerCase(),
    type,
    inForm: !!el.closest('form'),
    isAnchor: el.tagName.toLowerCase() === 'a',
    text: (el.textContent || el.value || '').trim().slice(0, 40),
    visible,
  };
}
"""


def _is_safe(info) -> bool:
    if not info["visible"]:
        return False
    if info["isAnchor"]:
        return False
    text = (info["text"] or "").lower()
    if any(w in text for w in _UNSAFE_WORDS):
        return False
    # A <button> with no explicit type inside a form defaults to submit -> skip.
    if info["tag"] == "button" and info["inForm"] and info["type"] not in ("button",):
        return False
    if info["type"] in ("submit", "reset"):
        return False
    return True


async def run(page, result: PageResult, config, ctx) -> None:
    if not config.check_interactions:
        return
    url = result.url
    start_url = page.url

    try:
        handles = await page.query_selector_all("button, [role=button]")
    except Exception:
        return

    clicked = 0
    for handle in handles:
        if clicked >= config.max_interactions_per_page:
            break
        try:
            info = await handle.evaluate(_DESCRIBE_JS)
        except Exception:
            continue
        if not _is_safe(info):
            continue

        before = len(ctx.console)
        try:
            await handle.click(timeout=2000, no_wait_after=True)
            await page.wait_for_timeout(200)
        except Exception:
            continue
        clicked += 1

        new_errors = [m for m in ctx.console[before:]
                      if m["type"] in ("error", "pageerror")]
        if new_errors:
            result.add(Issue(
                Category.CONSOLE_ERRORS, url,
                "Clicking '{}' triggered a console error.".format(
                    info["text"] or info["tag"]),
                Severity.MEDIUM,
                repro_steps="Error: {}".format(new_errors[0]["text"][:200])))

        # If the interaction navigated away, stop (page context changed).
        if page.url != start_url:
            try:
                await page.go_back(wait_until="load", timeout=config.nav_timeout_ms)
                await page.wait_for_timeout(150)
            except Exception:
                pass
            break
