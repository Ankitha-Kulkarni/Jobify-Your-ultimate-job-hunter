from __future__ import annotations

import html
import json
import re
import urllib.request

from ..models import Job
from .manual import make_id

API = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"


def _strip_html(s: str) -> str:
    s = html.unescape(s)
    s = re.sub(r"<(br|/p|/li|/h\d)\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def fetch_greenhouse(board: str, timeout: int = 20) -> list[Job]:
    """Public Greenhouse job-board API (intended for public consumption, no login/scraping)."""
    req = urllib.request.Request(API.format(board=board), headers={"User-Agent": "jobhunter/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        data = json.load(r)
    jobs = []
    for j in data.get("jobs", []):
        title = j.get("title", "")
        url = j.get("absolute_url", "")
        jobs.append(
            Job(
                id=make_id(title, board, url),
                title=title,
                company=board,
                location=(j.get("location") or {}).get("name", ""),
                url=url,
                description=_strip_html(j.get("content", "")),
                source=f"greenhouse:{board}",
            )
        )
    return jobs
