"""Web Bug Hunter: a crawling QA agent that produces a structured bug report.

Given a single website URL, it crawls the same domain (max depth 3) and reports
functionality and UX issues across seven categories. It does not perform any
security testing and never touches authenticated/admin areas.
"""

__version__ = "0.1.0"
