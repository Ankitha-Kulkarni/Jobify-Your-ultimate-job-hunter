import json

import pytest

from jobhunter.config import Config
from jobhunter.llm import LLMError, MockClient
from jobhunter.models import Job, Profile, ScoreResult, SubScores
from jobhunter.scoring import prefilter, score_job
from jobhunter.scoring.scorer import weighted_overall

GOOD = {
    "sub_scores": {"skills_match": 4, "role_fit": 4, "logistics_fit": 4, "growth_interest": 4},
    "matched_skills": ["python"], "missing_skills": [], "deal_breakers_hit": [], "rationale": "ok",
}


def job(desc="python sql security analyst intern"):
    return Job(id="j1", title="Security Intern", company="X", description=desc)


def profile():
    return Profile(skills=["python", "sql"], target_roles=["security intern"], deal_breakers=["unpaid"])


def test_prefilter_passes_and_fails():
    ok, _ = prefilter(profile(), "python sql", job(), 0.03)
    assert ok
    ok, why = prefilter(profile(), "python", job("This is an unpaid role"), 0.03)
    assert not ok and "deal-breaker" in why
    ok, _ = prefilter(profile(), "python", job("cooking baking pastry chef"), 0.5)
    assert not ok


def test_weighted_overall_and_deal_breaker_cap():
    cfg = Config()
    r = ScoreResult(sub_scores=SubScores(skills_match=5, role_fit=5, logistics_fit=5, growth_interest=5))
    assert weighted_overall(r, cfg) == 5.0
    r.deal_breakers_hit = ["unpaid"]
    assert weighted_overall(r, cfg) == 2.0


def test_score_job_threshold_decision():
    cfg = Config()
    o = score_job(MockClient([json.dumps(GOOD)]), profile(), "cv", job(), cfg)
    assert o.overall == 4.0 and o.decision == "apply"
    low = dict(GOOD, sub_scores={"skills_match": 2, "role_fit": 2, "logistics_fit": 2, "growth_interest": 2})
    o = score_job(MockClient([json.dumps(low)]), profile(), "cv", job(), cfg)
    assert o.decision == "skip"


def test_structured_retry_recovers_from_bad_json():
    client = MockClient(["not json at all", "```json\n" + json.dumps(GOOD) + "\n```"])
    res = client.generate_structured("s", "p", ScoreResult)
    assert res.matched_skills == ["python"]
    assert len(client.calls) == 2


def test_structured_gives_up_after_retries():
    with pytest.raises(LLMError):
        MockClient(["bad"] * 5).generate_structured("s", "p", ScoreResult)
