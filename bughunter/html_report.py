"""Render a CrawlReport into a single self-contained HTML file.

Screenshots are inlined as base64 data URIs so the report is fully portable
(one file, no external assets). Styling is embedded inline.
"""

from __future__ import annotations

import base64
import datetime as _dt
import html
import os
from collections import defaultdict
from typing import List

from .context import RunContext
from .models import Category, CrawlReport, Severity

_CATEGORY_ORDER: List[Category] = [
    Category.BROKEN_LINKS,
    Category.FORM_VALIDATION,
    Category.RESPONSIVE,
    Category.PERFORMANCE,
    Category.CONSOLE_ERRORS,
    Category.SEO_ACCESSIBILITY,
    Category.NOTIFICATIONS,
]

_SEV_CLASS = {
    Severity.HIGH: "high",
    Severity.MEDIUM: "medium",
    Severity.LOW: "low",
}

_CSS = """
:root { --high:#d7263d; --medium:#f08a24; --low:#7a869a; --bg:#0f1419;
        --card:#1a2129; --text:#e6edf3; --muted:#9aa7b4; --accent:#3da9fc;
        --border:#2a333d; }
* { box-sizing: border-box; }
body { margin:0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,
       Helvetica,Arial,sans-serif; background:var(--bg); color:var(--text);
       line-height:1.5; }
.wrap { max-width: 1000px; margin: 0 auto; padding: 32px 20px 80px; }
h1 { font-size: 1.7rem; margin: 0 0 4px; }
h2 { font-size: 1.25rem; margin: 36px 0 12px; padding-bottom:6px;
     border-bottom:1px solid var(--border); }
.sub { color: var(--muted); font-size: .9rem; margin-bottom: 24px; }
a { color: var(--accent); word-break: break-all; }
.cards { display:flex; flex-wrap:wrap; gap:12px; margin: 16px 0 8px; }
.card { background:var(--card); border:1px solid var(--border); border-radius:10px;
        padding:14px 18px; min-width:120px; flex:1; }
.card .n { font-size:1.6rem; font-weight:700; }
.card .l { color:var(--muted); font-size:.8rem; text-transform:uppercase;
           letter-spacing:.04em; }
.card.high .n { color:var(--high); } .card.medium .n { color:var(--medium); }
.card.low .n { color:var(--low); }
table { width:100%; border-collapse:collapse; font-size:.9rem; margin:8px 0; }
th,td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--border);
        vertical-align:top; }
th { color:var(--muted); font-weight:600; }
.badge { display:inline-block; padding:2px 9px; border-radius:999px;
         font-size:.72rem; font-weight:700; text-transform:uppercase;
         letter-spacing:.03em; color:#fff; }
.badge.high{background:var(--high);} .badge.medium{background:var(--medium);}
.badge.low{background:var(--low);}
.issue { background:var(--card); border:1px solid var(--border);
         border-left-width:4px; border-radius:8px; padding:14px 16px;
         margin:10px 0; }
.issue.high{border-left-color:var(--high);}
.issue.medium{border-left-color:var(--medium);}
.issue.low{border-left-color:var(--low);}
.issue .desc { font-weight:600; margin:0 0 6px; }
.issue .meta { color:var(--muted); font-size:.85rem; margin:3px 0; }
.issue code { background:#0b0f14; padding:1px 5px; border-radius:4px; }
.issue img { max-width:100%; border:1px solid var(--border); border-radius:6px;
             margin-top:10px; display:block; }
details summary { cursor:pointer; color:var(--accent); font-size:.85rem;
                  margin-top:8px; }
.empty { color:var(--muted); font-style:italic; }
.pill { display:inline-block; background:#0b0f14; border:1px solid var(--border);
        border-radius:6px; padding:1px 8px; font-size:.8rem; color:var(--muted); }
.toc a { display:inline-block; margin-right:14px; font-size:.9rem; }
.priority li { margin:6px 0; }
footer { color:var(--muted); font-size:.8rem; margin-top:40px;
         border-top:1px solid var(--border); padding-top:16px; }
"""


def _esc(text) -> str:
    return html.escape(str(text)) if text is not None else ""


def _data_uri(output_dir: str, rel_path: str):
    if not rel_path:
        return None
    abs_path = os.path.join(output_dir, rel_path)
    try:
        with open(abs_path, "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode("ascii")
        return "data:image/png;base64,{}".format(b64)
    except Exception:
        return None


def _issue_html(issue, output_dir: str, embed: bool) -> str:
    sev = _SEV_CLASS[issue.severity]
    parts = ['<div class="issue {}">'.format(sev)]
    parts.append('<div class="desc">{} <span class="badge {}">{}</span></div>'.format(
        _esc(issue.description), sev, issue.severity.label))
    parts.append('<div class="meta">Page: <a href="{u}">{u}</a></div>'.format(
        u=_esc(issue.page_url)))
    if issue.repro_steps:
        parts.append('<div class="meta">Repro / details: {}</div>'.format(
            _esc(issue.repro_steps)))
    if issue.screenshot:
        src = _data_uri(output_dir, issue.screenshot) if embed else _esc(issue.screenshot)
        if src:
            parts.append(
                '<details><summary>Screenshot</summary>'
                '<img src="{}" alt="screenshot" loading="lazy"></details>'.format(src))
    parts.append("</div>")
    return "\n".join(parts)


def render(report: CrawlReport, ctx: RunContext, config, embed: bool = True) -> str:
    issues = report.all_issues
    by_cat = defaultdict(list)
    for iss in issues:
        by_cat[iss.category].append(iss)

    sev_counts = {Severity.HIGH: 0, Severity.MEDIUM: 0, Severity.LOW: 0}
    for iss in issues:
        sev_counts[iss.severity] += 1

    pages_crawled = len([p for p in report.pages
                         if p.depth is not None and p.depth >= 0])
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    out: List[str] = []

    out.append("<!DOCTYPE html>")
    out.append('<html lang="en"><head><meta charset="utf-8">')
    out.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    out.append("<title>Bug Report: {}</title>".format(_esc(report.domain)))
    out.append("<style>{}</style>".format(_CSS))
    out.append("</head><body><div class='wrap'>")

    out.append("<h1>Bug Report</h1>")
    out.append('<div class="sub">{} &middot; Generated {} by Web Bug Hunter v0.1</div>'.format(
        _esc(report.start_url), now))

    # Summary cards.
    out.append('<div class="cards">')
    out.append('<div class="card"><div class="n">{}</div><div class="l">Pages</div></div>'.format(pages_crawled))
    out.append('<div class="card"><div class="n">{}</div><div class="l">Total issues</div></div>'.format(len(issues)))
    out.append('<div class="card high"><div class="n">{}</div><div class="l">High</div></div>'.format(sev_counts[Severity.HIGH]))
    out.append('<div class="card medium"><div class="n">{}</div><div class="l">Medium</div></div>'.format(sev_counts[Severity.MEDIUM]))
    out.append('<div class="card low"><div class="n">{}</div><div class="l">Low</div></div>'.format(sev_counts[Severity.LOW]))
    out.append("</div>")

    # Category counts table.
    out.append("<h2>Issues by category</h2>")
    out.append('<div class="toc">')
    out.append("<table><tr><th>Category</th><th>Count</th></tr>")
    for cat in _CATEGORY_ORDER:
        anchor = cat.name.lower()
        out.append('<tr><td><a href="#{}">{}</a></td><td>{}</td></tr>'.format(
            anchor, _esc(cat.value), len(by_cat.get(cat, []))))
    out.append("</table></div>")

    # Priority findings.
    high = sorted([i for i in issues if i.severity == Severity.HIGH],
                  key=lambda x: x.sort_key())
    out.append("<h2>Priority findings (High severity)</h2>")
    if not high:
        out.append('<p class="empty">No high-severity issues.</p>')
    else:
        out.append('<ul class="priority">')
        for iss in high:
            out.append('<li><span class="badge high">High</span> [{}] {} &mdash; <code>{}</code></li>'.format(
                _esc(iss.category.value), _esc(iss.description), _esc(iss.page_url)))
        out.append("</ul>")

    # Per-category sections.
    for i, cat in enumerate(_CATEGORY_ORDER, start=1):
        cat_issues = sorted(by_cat.get(cat, []), key=lambda x: x.sort_key())
        out.append('<h2 id="{}">{}. {}</h2>'.format(cat.name.lower(), i, _esc(cat.value)))
        if not cat_issues:
            out.append('<p class="empty">No issues found.</p>')
            continue
        for iss in cat_issues:
            out.append(_issue_html(iss, config.output_dir, embed))

    # Appendix: pages crawled.
    out.append("<h2>Appendix A: Pages crawled</h2>")
    out.append("<table><tr><th>URL</th><th>Depth</th><th>HTTP</th>"
               "<th>Load (ms)</th><th>Issues</th></tr>")
    for p in report.pages:
        load = "{:.0f}".format(p.load_time_ms) if p.load_time_ms else "-"
        status = p.status if p.status is not None else (p.error or "-")
        depth = "-" if p.depth is not None and p.depth < 0 else p.depth
        out.append("<tr><td><a href='{u}'>{u}</a></td><td>{d}</td><td>{s}</td>"
                   "<td>{l}</td><td>{n}</td></tr>".format(
                       u=_esc(p.url), d=depth, s=_esc(status), l=load, n=len(p.issues)))
    out.append("</table>")

    if report.skipped:
        out.append("<h2>Appendix B: Skipped / out of scope</h2><ul>")
        for url, reason in report.skipped.items():
            out.append("<li><code>{}</code> &mdash; {}</li>".format(_esc(url), _esc(reason)))
        out.append("</ul>")

    if ctx.limitations:
        out.append("<h2>Appendix C: Notes &amp; limitations</h2><ul>")
        for note in ctx.limitations:
            out.append("<li>{}</li>".format(_esc(note)))
        out.append("</ul>")

    out.append("<footer>Scope: same-domain crawl, max depth {}. No security "
               "testing was performed. Authenticated/admin areas were not "
               "accessed.</footer>".format(config.max_depth))
    out.append("</div></body></html>")
    return "\n".join(out)
