# Web Bug Hunter

A crawling QA agent. Give it **one website URL** and it crawls the site
(same domain only, max depth 3) using a real headless browser, then produces a
**structured markdown bug report** covering functionality and UX issues.

It does **not** perform security testing and never touches authenticated, admin,
or login areas.

## Demo

A live crawl, end to end:

![Live crawl demo](marketing/demo_crawl.gif)

The generated self-contained HTML report:

![HTML report](marketing/slide2_report.png)

Catching a responsive bug at mobile width (375px):

![Responsive bug detection](marketing/slide3_bug.png)

> All demo assets are generated from the bundled, intentionally-buggy test
> fixture in [`tests/fixtures/`](tests/fixtures).

## What it checks

For every page visited:

1. **Broken links & assets** — internal/external links returning 4xx/5xx or
   timing out, broken images (missing `src` / failed render), broken CSS/JS
   references.
2. **Form validation** — for each form field it probes empty submission,
   special characters, emoji, extremely long strings, and field-specific edge
   cases (email format, phone non-numeric / wrong digit count) using the HTML5
   Constraint Validation API (no data is sent to the server by default). It
   reports whether validation is enforced or bypassed.
3. **Responsive / cross-device** — renders at mobile (375px), tablet (768px),
   and desktop (1440px) and flags horizontal scroll, overflowing/cut-off
   elements, and unusably small touch targets (with screenshots).
4. **Performance** — per-page load time (Navigation Timing) and render-blocking
   resources; flags pages over 3 seconds.
5. **Console errors** — JavaScript errors/warnings captured on load and during
   form-input interactions.
6. **SEO / accessibility basics** — missing titles, meta descriptions, alt text,
   `lang`, missing/skipped headings, and missing/malformed `robots.txt` /
   `sitemap.xml`.
7. **Notification / trigger verification** — checks whether forms expose any
   feedback/confirmation mechanism. Real success-message verification (which
   requires submitting data) is opt-in via `--submit-forms`.

Console errors are also captured on **key interactions**: the agent clicks a few
*safe* buttons (never submits, links, or destructive actions) and records any
errors they trigger. Accessibility coverage additionally flags form controls
that have no associated label.

## Install

Requires Python 3.8+.

```bash
cd web-bug-hunter
pip install -r requirements.txt
python -m playwright install chromium
```

## Usage

```bash
python main.py https://example.com
```

Common options:

```bash
python main.py https://example.com \
  --max-depth 3 \
  --max-pages 40 \
  --output report \
  --slow-threshold 3.0
```

| Flag | Description |
| --- | --- |
| `--max-depth N` | Max crawl depth from the start URL (default 3). |
| `--max-pages N` | Cap on pages visited (default 50). |
| `--output DIR` | Output directory for the report + screenshots. |
| `--slow-threshold S` | Seconds above which a load is flagged (default 3). |
| `--no-forms` | Skip form validation testing. |
| `--no-screenshots` | Don't capture screenshots. |
| `--no-interactions` | Don't click buttons to test interaction console errors. |
| `--no-json` | Don't write the machine-readable `bug-report.json`. |
| `--no-html` | Don't write the self-contained `bug-report.html`. |
| `--ignore-robots` | Crawl pages even if `robots.txt` disallows them. |
| `--delay S` | Politeness delay (seconds) between page loads (default 0). |
| `--quiet` | Suppress live per-page progress output. |
| `--concurrency N` | Concurrent link/asset HTTP checks per page (default 12). |
| `--include-auth-forms` | Test forms with password fields (off by default). |
| `--submit-forms` | Actually submit valid data to verify success messages. |
| `--headed` | Run the browser with a visible window. |

## Output

Three files are written:

- `<output>/bug-report.md` — human-readable report. Starts with a summary, a
  per-category count table, and a **Priority findings** list of all
  high-severity issues, followed by issues grouped by category. Each issue lists
  the page URL, description, severity (Low/Medium/High by user impact), and
  reproduction steps or a screenshot where available.
- `<output>/bug-report.html` — a **self-contained** styled report (all
  screenshots inlined as base64, no external assets) you can open in any browser
  or email to a stakeholder. Severity-colored cards, a clickable category index,
  priority findings, and collapsible screenshots.
- `<output>/bug-report.json` — the same data in a machine-readable structure
  (severity counts, per-category counts, full issue list, per-page metadata) for
  CI pipelines or dashboards.

Screenshots are also saved individually under `<output>/screenshots/`.

## Crawl politeness

By default the agent fetches `robots.txt` and **honors its disallow rules**
(skipped URLs appear in the report's "Skipped / out of scope" appendix). If
`robots.txt` declares a crawl-delay, it is respected; you can also set a fixed
delay with `--delay`. Use `--ignore-robots` to override (e.g. on a site you own).

While crawling, live progress is printed to stderr (one line per page with its
HTTP status, load time, and issue count); use `--quiet` to disable.

## Scope & safety

- Same-domain only, depth-limited crawl.
- Skips URLs that look like login/admin/account/dashboard areas.
- Skips forms containing password fields (treated as auth).
- No injection, fuzzing, header analysis, or any security testing.
- Does not submit real form data unless `--submit-forms` is passed.

## License

Released under the [MIT License](LICENSE).
