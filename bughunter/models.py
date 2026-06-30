"""Core data structures shared across the crawler, checks and reporter."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class Severity(enum.Enum):
    """User-impact based severity ordering (higher value == more severe)."""

    LOW = 1
    MEDIUM = 2
    HIGH = 3

    @property
    def label(self) -> str:
        return self.name.capitalize()


class Category(enum.Enum):
    """The seven reporting categories required by the spec."""

    BROKEN_LINKS = "Broken Links & Assets"
    FORM_VALIDATION = "Form Validation"
    RESPONSIVE = "Responsive / Cross-Device"
    PERFORMANCE = "Performance"
    CONSOLE_ERRORS = "Console Errors"
    SEO_ACCESSIBILITY = "SEO / Accessibility Basics"
    NOTIFICATIONS = "Notification / Trigger Verification"


@dataclass
class Issue:
    """A single reported problem found on a page."""

    category: Category
    page_url: str
    description: str
    severity: Severity
    repro_steps: Optional[str] = None
    screenshot: Optional[str] = None

    def sort_key(self):
        # Most severe first, then by page for stable grouping.
        return (-self.severity.value, self.page_url, self.description)


@dataclass
class PageResult:
    """Everything captured for a single visited page."""

    url: str
    depth: int
    status: Optional[int] = None
    load_time_ms: Optional[float] = None
    title: Optional[str] = None
    error: Optional[str] = None
    issues: List[Issue] = field(default_factory=list)

    def add(self, issue: Issue) -> None:
        self.issues.append(issue)


@dataclass
class CrawlReport:
    """Aggregate result for the whole crawl."""

    start_url: str
    domain: str
    pages: List[PageResult] = field(default_factory=list)
    skipped: Dict[str, str] = field(default_factory=dict)  # url -> reason

    @property
    def all_issues(self) -> List[Issue]:
        out: List[Issue] = []
        for p in self.pages:
            out.extend(p.issues)
        return out
