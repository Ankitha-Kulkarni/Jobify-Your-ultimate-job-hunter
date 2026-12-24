import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from jobhunter.web import app as web  # noqa: E402

client = TestClient(web.app)

PROFILE = {"target_roles": ["security intern"], "skills": ["python", "sql"], "deal_breakers": ["unpaid"]}
JOB = {"id": "j1", "title": "Security Intern", "company": "X", "description": "python sql security analyst intern logs"}


def body(**kw):
    b = {"profile": PROFILE, "cv_text": "python sql security", "job": JOB, "llm": {"model": "mock"}}
    b.update(kw)
    return b


def test_health_and_index():
    assert client.get("/healthz").json()["ok"] is True
    r = client.get("/")
    assert r.status_code == 200 and "JobHunter" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_score_job_mock():
    r = client.post("/api/score-job", json=body())
    assert r.status_code == 200
    d = r.json()
    assert d["decision"] in {"apply", "skip"} and 0 <= d["overall"] <= 5


def test_prefilter_deal_breaker():
    job = dict(JOB, description="This is an unpaid role. python sql")
    d = client.post("/api/score-job", json=body(job=job)).json()
    assert d["decision"] == "skip" and "deal-breaker" in d["reason"]


def test_model_allowlist():
    r = client.post("/api/score-job", json=body(llm={"model": "ollama/llama3"}))
    assert r.status_code == 400


def test_prep_job_mock():
    r = client.post("/api/prep-job", json={k: v for k, v in body().items() if k != "apply_threshold"})
    assert r.status_code == 200
    assert set(r.json()) == {"tailored_cv", "diff", "answers", "recruiter_message"}


def test_access_token(monkeypatch):
    monkeypatch.setenv("JOBHUNTER_ACCESS_TOKEN", "secret")
    assert client.post("/api/score-job", json=body()).status_code == 401
    ok = client.post("/api/score-job", json=body(), headers={"X-Access-Token": "secret"})
    assert ok.status_code == 200


def test_bad_board_token_rejected():
    assert client.post("/api/fetch-board", json={"board": "../etc/passwd"}).status_code == 422


def test_open_server_needs_visitor_key(monkeypatch):
    monkeypatch.delenv("JOBHUNTER_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("JOBHUNTER_ALLOW_SERVER_KEYS", raising=False)
    r = client.post("/api/score-job", json=body(llm={"model": "openai/gpt-4o"}))
    assert r.status_code == 400 and "API key" in r.json()["detail"]


def test_wrong_codes_are_rate_limited(monkeypatch):
    monkeypatch.setenv("JOBHUNTER_ACCESS_TOKEN", "secret")
    monkeypatch.setattr(web, "RATE_LIMIT_PER_MIN", 2)
    web._hits.clear()
    codes = [client.post("/api/score-job", json=body()).status_code for _ in range(3)]
    web._hits.clear()
    assert codes == [401, 401, 429]


def test_chunked_upload_rejected():
    r = client.post("/api/score-job", content=iter([b"{}"]))
    assert r.status_code == 411
