from __future__ import annotations

import hashlib
import re
from pathlib import Path

from ..models import Job


def make_id(*parts: str) -> str:
    h = hashlib.sha1("|".join(parts).encode()).hexdigest()[:8]
    slug = re.sub(r"[^a-z0-9]+", "-", parts[0].lower()).strip("-")[:30] or "job"
    return f"{slug}-{h}"


def parse_job_file(path: Path) -> Job:
    """Format: first line '# Title', optional 'Company:', 'Location:', 'URL:' lines, then description."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    title = path.stem
    if lines and lines[0].startswith("#"):
        title = lines[0].lstrip("# ").strip()
    meta = {"company": "Unknown", "location": "", "url": ""}
    for line in lines[:10]:
        m = re.match(r"^(Company|Location|URL):\s*(.+)$", line.strip(), re.I)
        if m:
            meta[m.group(1).lower()] = m.group(2).strip()
    return Job(
        id=make_id(title, meta["company"], meta["url"] or path.name),
        title=title,
        company=meta["company"],
        location=meta["location"],
        url=meta["url"],
        description=text,
        source="manual",
    )


def load_jobs_from_dir(directory: str | Path) -> list[Job]:
    d = Path(directory)
    files = sorted(p for p in d.glob("*") if p.suffix.lower() in {".md", ".txt"})
    return [parse_job_file(p) for p in files]
