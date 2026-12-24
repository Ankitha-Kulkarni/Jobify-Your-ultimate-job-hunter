from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from . import __version__
from .config import load_config, load_profile
from .llm import LLMError, get_client
from .models import Outcome
from .prep import prepare_materials
from .scoring import prefilter, score_job
from .sources import fetch_greenhouse, load_jobs_from_dir
from .tracker import STATUSES, Tracker


def cmd_run(a: argparse.Namespace) -> int:
    cfg = load_config(a.config)
    profile, cv = load_profile(a.profile)
    jobs = load_jobs_from_dir(a.jobs)
    if not jobs:
        print(f"No .md/.txt job files found in {a.jobs}")
        return 1
    out_dir = Path(a.out)
    tracker = Tracker(out_dir / "tracker.db")
    scorer_client = get_client(cfg.llm.scoring)
    writer_client = get_client(cfg.llm.writing)

    outcomes: list[Outcome] = []
    for i, job in enumerate(jobs, 1):
        ok, why = prefilter(profile, cv, job, cfg.scoring.prefilter_min_overlap)
        if not ok:
            o = Outcome(job=job, overall=0.0, decision="skip", reason=f"prefilter: {why}")
        else:
            try:
                o = score_job(scorer_client, profile, cv, job, cfg)
            except LLMError as e:
                print(f"[{i}/{len(jobs)}] {job.title}: scoring failed ({e})", file=sys.stderr)
                continue
        outcomes.append(o)
        tracker.upsert(o)
        print(f"[{i}/{len(jobs)}] {o.overall:>4.1f}  {o.decision:<5}  {job.title} @ {job.company}")

    outcomes.sort(key=lambda o: o.overall, reverse=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "ranked_jobs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "id", "score", "decision", "title", "company", "location", "url", "matched", "missing", "reason"])
        for r, o in enumerate(outcomes, 1):
            res = o.result
            w.writerow([r, o.job.id, o.overall, o.decision, o.job.title, o.job.company, o.job.location, o.job.url,
                        "; ".join(res.matched_skills) if res else "", "; ".join(res.missing_skills) if res else "", o.reason])
    print(f"\nRanked list: {out_dir / 'ranked_jobs.csv'}")

    if a.prep:
        for o in outcomes:
            if o.decision == "apply":
                try:
                    folder = prepare_materials(writer_client, profile, cv, o, cfg, out_dir / "applications")
                    print(f"Prepared: {folder}")
                except LLMError as e:
                    print(f"Prep failed for {o.job.title}: {e}", file=sys.stderr)
        print("Review the materials, then apply yourself. JobHunter never submits anything.")
    return 0


def cmd_fetch(a: argparse.Namespace) -> int:
    jobs = fetch_greenhouse(a.board)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for j in jobs:
        body = f"# {j.title}\nCompany: {j.company}\nLocation: {j.location}\nURL: {j.url}\n\n{j.description}\n"
        (out / f"{j.id}.md").write_text(body, encoding="utf-8")
    print(f"Saved {len(jobs)} jobs from greenhouse:{a.board} to {out}")
    return 0


def cmd_status(a: argparse.Namespace) -> int:
    t = Tracker(Path(a.out) / "tracker.db")
    if a.mark:
        job_id, status = a.mark
        print("Updated." if t.mark(job_id, status) else f"No job with id {job_id}")
        return 0
    for (jid, title, company, score, decision, status) in t.rows():
        print(f"{score:>4.1f}  {status:<9} {jid}  {title} @ {company}")
    print("\nFunnel:", t.funnel())
    return 0


def cmd_serve(a: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError:
        print('Web UI needs extra deps: pip install "jobhunter[web]"')
        return 1
    print(f"JobHunter UI: http://{a.host}:{a.port}")
    uvicorn.run("jobhunter.web.app:app", host=a.host, port=a.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="jobhunter", description="Score jobs against your CV and prepare applications. Never auto-submits.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="score a folder of job files")
    r.add_argument("--profile", default="profile.yaml")
    r.add_argument("--config", default="config.yaml")
    r.add_argument("--jobs", default="jobs")
    r.add_argument("--out", default="output")
    r.add_argument("--prep", action="store_true", help="generate tailored CV/answers/message for jobs scoring above threshold")
    r.set_defaults(func=cmd_run)

    f = sub.add_parser("fetch", help="download jobs from a public Greenhouse board")
    f.add_argument("--board", required=True, help="board token, e.g. 'anthropic'")
    f.add_argument("--out", default="jobs")
    f.set_defaults(func=cmd_fetch)

    s = sub.add_parser("status", help="show tracker / update a job's status")
    s.add_argument("--out", default="output")
    s.add_argument("--mark", nargs=2, metavar=("JOB_ID", "STATUS"), help=f"one of: {', '.join(STATUSES)}")
    s.set_defaults(func=cmd_status)

    w = sub.add_parser("serve", help="start the web interface")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=8000)
    w.set_defaults(func=cmd_serve)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
