"""Runtime configuration for a crawl."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


# Standard viewport widths required by the spec (width, height, label).
DEFAULT_VIEWPORTS: List[Dict] = [
    {"label": "mobile", "width": 375, "height": 812},
    {"label": "tablet", "width": 768, "height": 1024},
    {"label": "desktop", "width": 1440, "height": 900},
]


@dataclass
class Config:
    start_url: str
    max_depth: int = 3
    max_pages: int = 50
    # Wall-clock threshold (seconds) above which a page load is flagged.
    slow_page_threshold_s: float = 3.0
    nav_timeout_ms: int = 30000
    request_timeout_ms: int = 15000
    headless: bool = True
    output_dir: str = "report"
    test_forms: bool = True
    # Skip forms containing password fields (treated as auth/login -> out of scope).
    skip_auth_forms: bool = True
    # Actually submit valid data to verify a success/confirmation message.
    # Off by default to avoid sending real data to live endpoints.
    submit_valid_forms: bool = False
    take_screenshots: bool = True
    viewports: List[Dict] = field(default_factory=lambda: list(DEFAULT_VIEWPORTS))
    # Cap the number of links/assets HTTP-checked per page to bound runtime.
    max_link_checks_per_page: int = 80
    # Number of link/asset HTTP checks to run concurrently per page.
    link_check_concurrency: int = 12
    # Print live progress to stderr as pages are crawled.
    verbose: bool = True
    # Click safe buttons and capture console errors triggered by interactions.
    check_interactions: bool = True
    # Max safe buttons to click per page during interaction testing.
    max_interactions_per_page: int = 6
    # Also write a machine-readable JSON report next to the markdown.
    json_output: bool = True
    # Also write a self-contained HTML report (screenshots inlined as base64).
    html_output: bool = True
    # Respect robots.txt disallow rules while crawling.
    respect_robots: bool = True
    # Fixed politeness delay (seconds) between page loads. robots.txt
    # crawl-delay, if larger, takes precedence.
    crawl_delay_s: float = 0.0
    user_agent: str = (
        "Mozilla/5.0 (compatible; WebBugHunter/0.1; +qa-agent) "
        "Chrome/Playwright"
    )
