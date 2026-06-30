"""High-level orchestration: crawl, render, and write the report to disk."""

from __future__ import annotations

import json
import os

from . import html_report as html_mod
from . import report as report_mod
from .config import Config
from .crawler import crawl


async def run(config: Config) -> str:
    os.makedirs(config.output_dir, exist_ok=True)
    crawl_report, ctx = await crawl(config)
    markdown = report_mod.render(crawl_report, ctx, config)

    report_path = os.path.join(config.output_dir, "bug-report.md")
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write(markdown)

    if config.json_output:
        json_path = os.path.join(config.output_dir, "bug-report.json")
        with open(json_path, "w", encoding="utf-8") as fh:
            json.dump(report_mod.to_dict(crawl_report, ctx, config), fh,
                      indent=2, ensure_ascii=False)

    if config.html_output:
        html_path = os.path.join(config.output_dir, "bug-report.html")
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(html_mod.render(crawl_report, ctx, config, embed=True))

    return report_path
