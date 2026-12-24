from __future__ import annotations

import re

from ..models import Job, Profile

_WORD = re.compile(r"[a-z0-9\+\#\.]{2,}")
_STOP = {"and", "the", "for", "with", "you", "our", "are", "will", "your", "have", "this", "that", "from", "team"}


def _tokens(text: str) -> set[str]:
    return {t for t in _WORD.findall(text.lower()) if t not in _STOP}


def prefilter(profile: Profile, cv_text: str, job: Job, min_overlap: float) -> tuple[bool, str]:
    """Cheap, no-LLM check. Returns (passes, reason).
    Overlap = share of the job's distinctive terms that also appear in profile+CV."""
    hay = f"{job.title}\n{job.description}".lower()
    for db in profile.deal_breakers:
        if db.lower() in hay:
            return False, f"deal-breaker found in posting: '{db}'"

    job_terms = _tokens(f"{job.title} {job.description}")
    if not job_terms:
        return False, "empty job description"
    my_terms = _tokens(" ".join(profile.skills + profile.target_roles + profile.preferences.interests) + " " + cv_text)
    overlap = len(job_terms & my_terms) / len(job_terms)
    if overlap < min_overlap:
        return False, f"keyword overlap {overlap:.2f} below {min_overlap:.2f}"
    return True, f"keyword overlap {overlap:.2f}"
