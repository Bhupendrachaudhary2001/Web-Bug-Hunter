#!/usr/bin/env python3
"""Web Bug Hunter CLI.

Usage:
    python main.py https://example.com
    python main.py https://example.com --max-depth 3 --max-pages 40 --output report
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from bughunter.config import Config
from bughunter.runner import run


def _build_config(argv=None) -> Config:
    p = argparse.ArgumentParser(
        prog="web-bug-hunter",
        description="Crawl a website (same domain, max depth 3) and produce a "
                    "functionality/UX bug report. No security testing.")
    p.add_argument("url", help="Start URL, e.g. https://example.com")
    p.add_argument("--max-depth", type=int, default=3,
                   help="Maximum crawl depth from the start URL (default: 3).")
    p.add_argument("--max-pages", type=int, default=50,
                   help="Maximum number of pages to visit (default: 50).")
    p.add_argument("--output", default="report",
                   help="Output directory for the report and screenshots.")
    p.add_argument("--slow-threshold", type=float, default=3.0,
                   help="Seconds above which a page load is flagged (default: 3).")
    p.add_argument("--no-forms", action="store_true",
                   help="Skip form validation testing.")
    p.add_argument("--no-screenshots", action="store_true",
                   help="Do not capture screenshots.")
    p.add_argument("--no-interactions", action="store_true",
                   help="Do not click buttons to test for interaction console errors.")
    p.add_argument("--no-json", action="store_true",
                   help="Do not write the machine-readable bug-report.json.")
    p.add_argument("--no-html", action="store_true",
                   help="Do not write the self-contained bug-report.html.")
    p.add_argument("--ignore-robots", action="store_true",
                   help="Crawl pages even if robots.txt disallows them.")
    p.add_argument("--delay", type=float, default=0.0,
                   help="Politeness delay in seconds between page loads (default 0).")
    p.add_argument("--quiet", action="store_true",
                   help="Suppress live per-page progress output.")
    p.add_argument("--concurrency", type=int, default=12,
                   help="Concurrent link/asset HTTP checks per page (default 12).")
    p.add_argument("--include-auth-forms", action="store_true",
                   help="Do not skip forms containing password fields (off by default).")
    p.add_argument("--submit-forms", action="store_true",
                   help="Actually submit valid data to verify success messages "
                        "(may send real data; off by default).")
    p.add_argument("--headed", action="store_true",
                   help="Run the browser with a visible window.")
    args = p.parse_args(argv)

    url = args.url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    return Config(
        start_url=url,
        max_depth=args.max_depth,
        max_pages=args.max_pages,
        output_dir=args.output,
        slow_page_threshold_s=args.slow_threshold,
        test_forms=not args.no_forms,
        take_screenshots=not args.no_screenshots,
        skip_auth_forms=not args.include_auth_forms,
        submit_valid_forms=args.submit_forms,
        headless=not args.headed,
        check_interactions=not args.no_interactions,
        json_output=not args.no_json,
        html_output=not args.no_html,
        respect_robots=not args.ignore_robots,
        crawl_delay_s=args.delay,
        verbose=not args.quiet,
        link_check_concurrency=args.concurrency,
    )


def main(argv=None) -> int:
    config = _build_config(argv)
    print("Crawling {} (max depth {}, max {} pages)...".format(
        config.start_url, config.max_depth, config.max_pages), file=sys.stderr)
    report_path = asyncio.run(run(config))
    print("\nReport written to: {}".format(report_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
