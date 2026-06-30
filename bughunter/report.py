"""Render a CrawlReport into a grouped markdown bug report."""

from __future__ import annotations

import datetime as _dt
from collections import defaultdict
from typing import List

from .context import RunContext
from .models import Category, CrawlReport, Issue, Severity

_SEV_BADGE = {
    Severity.HIGH: "**High**",
    Severity.MEDIUM: "**Medium**",
    Severity.LOW: "Low",
}

# Category display order matches the spec's numbered list.
_CATEGORY_ORDER: List[Category] = [
    Category.BROKEN_LINKS,
    Category.FORM_VALIDATION,
    Category.RESPONSIVE,
    Category.PERFORMANCE,
    Category.CONSOLE_ERRORS,
    Category.SEO_ACCESSIBILITY,
    Category.NOTIFICATIONS,
]


def _issue_block(issue: Issue) -> str:
    lines = [
        "- **Page:** {}".format(issue.page_url),
        "  - **Issue:** {}".format(issue.description),
        "  - **Severity:** {}".format(_SEV_BADGE[issue.severity]),
    ]
    if issue.repro_steps:
        lines.append("  - **Repro / details:** {}".format(issue.repro_steps))
    if issue.screenshot:
        lines.append("  - **Screenshot:** ![{}]({})".format(
            issue.screenshot, issue.screenshot))
    return "\n".join(lines)


def to_dict(report: CrawlReport, ctx: RunContext, config) -> dict:
    """Serialize the full report to a JSON-friendly dict."""
    issues = report.all_issues
    sev_counts = {"high": 0, "medium": 0, "low": 0}
    for iss in issues:
        sev_counts[iss.severity.name.lower()] += 1

    by_cat = defaultdict(int)
    for iss in issues:
        by_cat[iss.category.value] += 1

    return {
        "start_url": report.start_url,
        "domain": report.domain,
        "pages_crawled": len([p for p in report.pages
                              if p.depth is not None and p.depth >= 0]),
        "max_depth": config.max_depth,
        "severity_counts": sev_counts,
        "issues_by_category": {cat.value: by_cat.get(cat.value, 0)
                               for cat in _CATEGORY_ORDER},
        "issues": [
            {
                "category": iss.category.value,
                "page_url": iss.page_url,
                "description": iss.description,
                "severity": iss.severity.label,
                "repro_steps": iss.repro_steps,
                "screenshot": iss.screenshot,
            }
            for iss in sorted(issues, key=lambda x: x.sort_key())
        ],
        "pages": [
            {
                "url": p.url,
                "depth": p.depth,
                "status": p.status,
                "load_time_ms": p.load_time_ms,
                "title": p.title,
                "error": p.error,
                "issue_count": len(p.issues),
            }
            for p in report.pages
        ],
        "skipped": report.skipped,
        "limitations": ctx.limitations,
    }


def render(report: CrawlReport, ctx: RunContext, config) -> str:
    issues = report.all_issues
    by_cat = defaultdict(list)
    for iss in issues:
        by_cat[iss.category].append(iss)

    sev_counts = {Severity.HIGH: 0, Severity.MEDIUM: 0, Severity.LOW: 0}
    for iss in issues:
        sev_counts[iss.severity] += 1

    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    out: List[str] = []
    out.append("# Bug Report: {}".format(report.start_url))
    out.append("")
    out.append("_Generated {} by Web Bug Hunter v0.1._".format(now))
    out.append("")

    # ---- Summary ----
    out.append("## Summary")
    out.append("")
    out.append("| Metric | Value |")
    out.append("| --- | --- |")
    out.append("| Start URL | {} |".format(report.start_url))
    out.append("| Domain | {} |".format(report.domain))
    out.append("| Pages crawled | {} |".format(
        len([p for p in report.pages if p.depth is not None and p.depth >= 0])))
    out.append("| Max depth | {} |".format(config.max_depth))
    out.append("| Total issues | {} |".format(len(issues)))
    out.append("| High severity | {} |".format(sev_counts[Severity.HIGH]))
    out.append("| Medium severity | {} |".format(sev_counts[Severity.MEDIUM]))
    out.append("| Low severity | {} |".format(sev_counts[Severity.LOW]))
    out.append("")

    out.append("### Issues by category")
    out.append("")
    out.append("| Category | Count |")
    out.append("| --- | --- |")
    for cat in _CATEGORY_ORDER:
        out.append("| {} | {} |".format(cat.value, len(by_cat.get(cat, []))))
    out.append("")

    # ---- Priority findings (High severity) ----
    high = sorted([i for i in issues if i.severity == Severity.HIGH],
                  key=lambda x: x.sort_key())
    out.append("### Priority findings (High severity)")
    out.append("")
    if not high:
        out.append("_No high-severity issues._")
    else:
        for iss in high:
            out.append("- [{}] {} — `{}`".format(
                iss.category.value, iss.description, iss.page_url))
    out.append("")

    # ---- Per category ----
    for i, cat in enumerate(_CATEGORY_ORDER, start=1):
        cat_issues = sorted(by_cat.get(cat, []), key=lambda x: x.sort_key())
        out.append("## {}. {}".format(i, cat.value))
        out.append("")
        if not cat_issues:
            out.append("_No issues found._")
            out.append("")
            continue
        for iss in cat_issues:
            out.append(_issue_block(iss))
            out.append("")

    # ---- Pages crawled ----
    out.append("## Appendix A: Pages Crawled")
    out.append("")
    out.append("| URL | Depth | HTTP | Load (ms) | Issues |")
    out.append("| --- | --- | --- | --- | --- |")
    for p in report.pages:
        load = "{:.0f}".format(p.load_time_ms) if p.load_time_ms else "-"
        status = p.status if p.status is not None else (p.error or "-")
        depth = "-" if p.depth is not None and p.depth < 0 else p.depth
        out.append("| {} | {} | {} | {} | {} |".format(
            p.url, depth, status, load, len(p.issues)))
    out.append("")

    # ---- Skipped ----
    if report.skipped:
        out.append("## Appendix B: Skipped / Out of Scope")
        out.append("")
        for url, reason in report.skipped.items():
            out.append("- `{}` — {}".format(url, reason))
        out.append("")

    # ---- Limitations ----
    if ctx.limitations:
        out.append("## Appendix C: Notes & Limitations")
        out.append("")
        for note in ctx.limitations:
            out.append("- {}".format(note))
        out.append("")

    out.append("---")
    out.append("")
    out.append("_Scope: same-domain crawl, max depth {}. No security testing was "
               "performed. Authenticated/admin areas were not accessed._".format(
                   config.max_depth))
    out.append("")
    return "\n".join(out)
