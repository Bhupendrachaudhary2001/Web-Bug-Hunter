"""Shared per-run state passed to every check."""

from __future__ import annotations

import os
import re
from typing import Dict, List


class RunContext:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        self.screenshot_dir = os.path.join(output_dir, "screenshots")
        os.makedirs(self.screenshot_dir, exist_ok=True)

        # Reset per page by the crawler.
        self.console: List[Dict] = []
        self.failed_responses: List[Dict] = []

        # Cross-page memo to avoid re-checking the same URLs.
        self.checked_urls = set()
        self.broken_urls: Dict[str, str] = {}

        self.skips: Dict[str, str] = {}
        self.limitations: List[str] = []
        self._shot_counter = 0

    def reset_page(self) -> None:
        self.console = []
        self.failed_responses = []

    def note_skip(self, key: str, reason: str) -> None:
        self.skips[key] = reason

    def note_limitation(self, msg: str) -> None:
        if msg not in self.limitations:
            self.limitations.append(msg)

    async def screenshot(self, page, suffix: str) -> str:
        self._shot_counter += 1
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", suffix)[:40]
        name = "shot_{:03d}_{}.png".format(self._shot_counter, slug)
        path = os.path.join(self.screenshot_dir, name)
        try:
            await page.screenshot(path=path, full_page=False)
        except Exception:
            return None
        # Return a path relative to the report file for portable markdown links.
        return os.path.join("screenshots", name)
