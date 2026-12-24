"""Stateless FastAPI backend + static frontend.

Design for safe deployment:
- No database, no files written. CV, jobs and results live in the user's browser (localStorage).
- API keys are sent per request, used once, never stored or logged.
- Optional shared access code (JOBHUNTER_ACCESS_TOKEN), per-IP rate limit, request size cap,
  model allow-list, strict CSP, no outbound requests except the fixed Greenhouse API host.
"""
from __future__ import annotations

import hmac
import os
import threading
import time
import urllib.error
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import __version__
from ..config import Config, ModelCfg
from ..llm import LLMError, get_client
from ..models import Job, Outcome, Profile
from ..prep import generate_materials
from ..scoring import prefilter, score_job
from ..sources import fetch_greenhouse

STATIC = Path(__file__).parent / "static"
MAX_BODY_BYTES = 500_000
MAX_BOARD_JOBS = 50
ALLOWED_PREFIXES = tuple(
    p.strip()
    for p in os.getenv("JOBHUNTER_ALLOWED_PREFIXES", "mock,anthropic/,openai/,gemini/").split(",")
    if p.strip()
)
RATE_LIMIT_PER_MIN = int(os.getenv("JOBHUNTER_RATE_LIMIT", "60"))

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()

app = FastAPI(title="JobHunter", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)


def client_ip(request: Request) -> str:
    # Render appends to X-Forwarded-For, so its first entry is client-controlled.
    # CF-Connecting-IP is set by the Cloudflare edge in front of Render.
    if os.getenv("RENDER"):
        ip = request.headers.get("cf-connecting-ip")
        if ip:
            return ip
    return request.client.host if request.client else "unknown"


def rate_limit(request: Request) -> None:
    ip = client_ip(request)
    now = time.monotonic()
    with _lock:
        if len(_hits) > 10_000:
            _hits.clear()
        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_LIMIT_PER_MIN:
            raise HTTPException(429, "Too many requests. Please slow down a little.")
        q.append(now)


def guard(request: Request) -> None:
    rate_limit(request)
    token = os.getenv("JOBHUNTER_ACCESS_TOKEN")
    if token:
        given = request.headers.get("x-access-token", "")
        if not hmac.compare_digest(given.encode(), token.encode()):
            raise HTTPException(401, "Access code required or incorrect.")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    # Require a declared length so chunked uploads can't slip past the size cap.
    resp = None
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if not length.isdigit() or "transfer-encoding" in request.headers:
            resp = JSONResponse({"detail": "Content-Length required."}, status_code=411)
        elif int(length) > MAX_BODY_BYTES:
            resp = JSONResponse({"detail": "Request too large."}, status_code=413)
    if resp is None:
        resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    return resp


# ---------- request models ----------
class LLMSettings(BaseModel):
    model: str = Field("mock", max_length=100)
    api_key: str | None = Field(None, max_length=400)
    temperature: float = Field(0.2, ge=0, le=1.5)


class JobIn(BaseModel):
    id: str = Field(max_length=64)
    title: str = Field(max_length=300)
    company: str = Field("Unknown", max_length=200)
    location: str = Field("", max_length=200)
    url: str = Field("", max_length=1000)
    description: str = Field("", max_length=30000)


class ScoreRequest(BaseModel):
    profile: Profile
    cv_text: str = Field(max_length=40000)
    job: JobIn
    llm: LLMSettings
    apply_threshold: float = Field(4.0, ge=0, le=5)
    use_prefilter: bool = True


class PrepRequest(BaseModel):
    profile: Profile
    cv_text: str = Field(max_length=40000)
    job: JobIn
    llm: LLMSettings


class BoardRequest(BaseModel):
    board: str = Field(pattern=r"^[A-Za-z0-9_-]{1,60}$")


# ---------- helpers ----------
def _cfg(llm: LLMSettings, threshold: float = 4.0) -> Config:
    model = llm.model.strip()
    if not model.startswith(ALLOWED_PREFIXES):
        raise HTTPException(400, f"Model not allowed on this server. Allowed: {', '.join(ALLOWED_PREFIXES)}")
    # On an open deployment, LiteLLM must not fall back to the server's own provider keys.
    server_keys_ok = os.getenv("JOBHUNTER_ACCESS_TOKEN") or os.getenv("JOBHUNTER_ALLOW_SERVER_KEYS") == "1"
    if not model.startswith("mock") and not llm.api_key and not server_keys_ok:
        raise HTTPException(400, "Enter your own API key in Setup.")
    mc = ModelCfg(model=model, temperature=llm.temperature, api_key=llm.api_key or None)
    cfg = Config()
    cfg.llm.scoring = mc
    cfg.llm.writing = mc
    cfg.scoring.apply_threshold = threshold
    return cfg


def _safe(e: Exception, key: str | None) -> str:
    msg = str(e)
    if key:
        msg = msg.replace(key, "***")
    return msg[:500]


# ---------- routes ----------
@app.get("/healthz")
def healthz():
    return {"ok": True, "version": __version__}


@app.post("/api/score-job", dependencies=[Depends(guard)])
def api_score_job(req: ScoreRequest):
    cfg = _cfg(req.llm, req.apply_threshold)
    job = Job(**req.job.model_dump(), source="web")
    if req.use_prefilter:
        ok, why = prefilter(req.profile, req.cv_text, job, cfg.scoring.prefilter_min_overlap)
        if not ok:
            o = Outcome(job=job, overall=0.0, decision="skip", reason=f"Prefilter: {why}")
            return o.model_dump(exclude={"job"})
    try:
        o = score_job(get_client(cfg.llm.scoring), req.profile, req.cv_text, job, cfg)
    except LLMError as e:
        raise HTTPException(502, _safe(e, req.llm.api_key))
    return o.model_dump(exclude={"job"})


@app.post("/api/prep-job", dependencies=[Depends(guard)])
def api_prep_job(req: PrepRequest):
    cfg = _cfg(req.llm)
    job = Job(**req.job.model_dump(), source="web")
    try:
        return generate_materials(get_client(cfg.llm.writing), req.profile, req.cv_text, job, cfg)
    except LLMError as e:
        raise HTTPException(502, _safe(e, req.llm.api_key))


@app.post("/api/fetch-board", dependencies=[Depends(guard)])
def api_fetch_board(req: BoardRequest):
    try:
        jobs = fetch_greenhouse(req.board)
    except urllib.error.HTTPError as e:
        raise HTTPException(404 if e.code == 404 else 502, "Greenhouse board not found." if e.code == 404 else "Greenhouse error.")
    except Exception:
        raise HTTPException(502, "Could not reach Greenhouse.")
    out = [
        {
            "id": j.id, "title": j.title[:300], "company": j.company, "location": j.location[:200],
            "url": j.url[:1000], "description": j.description[:30000],
        }
        for j in jobs[:MAX_BOARD_JOBS]
    ]
    return {"jobs": out, "total": len(jobs)}


# Static frontend last, so /api routes win.
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
