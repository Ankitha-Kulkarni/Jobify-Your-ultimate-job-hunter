from __future__ import annotations

import yaml

from ..config import Config
from ..llm.base import LLMClient
from ..models import Job, Outcome, Profile, ScoreResult
from ..prompts_loader import load_prompt, render

DEAL_BREAKER_CAP = 2.0


def profile_text(profile: Profile) -> str:
    return yaml.safe_dump(profile.model_dump(exclude={"cv_path"}), sort_keys=False, allow_unicode=True)


def weighted_overall(result: ScoreResult, cfg: Config) -> float:
    w = cfg.scoring.weights
    s = result.sub_scores
    pairs = [
        (s.skills_match, w.skills_match),
        (s.role_fit, w.role_fit),
        (s.logistics_fit, w.logistics_fit),
        (s.growth_interest, w.growth_interest),
    ]
    total_w = sum(x for _, x in pairs) or 1.0
    overall = sum(v * x for v, x in pairs) / total_w
    if result.deal_breakers_hit:
        overall = min(overall, DEAL_BREAKER_CAP)
    return round(overall, 2)


def score_job(client: LLMClient, profile: Profile, cv_text: str, job: Job, cfg: Config) -> Outcome:
    max_chars = cfg.llm.scoring.max_context_chars
    prompt = render(
        load_prompt("score", cfg.prompts_dir),
        profile=profile_text(profile),
        cv=cv_text[:max_chars],
        title=job.title,
        company=job.company,
        location=job.location,
        description=job.description[:max_chars],
    )
    system = load_prompt("system", cfg.prompts_dir)
    result: ScoreResult = client.generate_structured(system, prompt, ScoreResult)
    overall = weighted_overall(result, cfg)
    decision = "apply" if overall >= cfg.scoring.apply_threshold else "skip"
    return Outcome(job=job, overall=overall, decision=decision, reason=result.rationale, result=result)
