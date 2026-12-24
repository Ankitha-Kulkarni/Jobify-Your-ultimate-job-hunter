from __future__ import annotations

import difflib
import json
from pathlib import Path

from .config import Config
from .llm.base import LLMClient
from .models import Job, Outcome, Profile
from .prompts_loader import load_prompt, render
from .scoring.scorer import profile_text


def generate_materials(client: LLMClient, profile: Profile, cv_text: str, job: Job, cfg: Config) -> dict[str, str]:
    """Return tailored CV, a diff against the original, answers and a recruiter message (strings)."""
    system = load_prompt("system", cfg.prompts_dir)
    mx = cfg.llm.writing.max_context_chars
    vals = dict(
        profile=profile_text(profile),
        cv=cv_text[:mx],
        title=job.title,
        company=job.company,
        description=job.description[:mx],
    )
    tailored = client.generate(system, render(load_prompt("tailor_cv", cfg.prompts_dir), **vals)).strip()
    # Review aid: shows exactly what the model changed so you can catch anything invented.
    diff = "\n".join(
        difflib.unified_diff(cv_text.splitlines(), tailored.splitlines(), "original_cv", "tailored_cv", lineterm="")
    )
    answers = client.generate(system, render(load_prompt("answers", cfg.prompts_dir), **vals)).strip()
    message = client.generate(system, render(load_prompt("recruiter_msg", cfg.prompts_dir), **vals)).strip()
    return {"tailored_cv": tailored, "diff": diff, "answers": answers, "recruiter_message": message}


def prepare_materials(client: LLMClient, profile: Profile, cv_text: str, outcome: Outcome, cfg: Config, out_dir: Path) -> Path:
    """CLI helper: write materials to disk. Never submits anything."""
    job = outcome.job
    folder = out_dir / job.id
    folder.mkdir(parents=True, exist_ok=True)
    m = generate_materials(client, profile, cv_text, job, cfg)
    (folder / "tailored_cv.md").write_text(m["tailored_cv"] + "\n", encoding="utf-8")
    (folder / "tailored_cv.diff").write_text(m["diff"] + "\n", encoding="utf-8")
    (folder / "answers.md").write_text(m["answers"] + "\n", encoding="utf-8")
    (folder / "recruiter_message.txt").write_text(m["recruiter_message"] + "\n", encoding="utf-8")
    (folder / "score.json").write_text(
        json.dumps(outcome.model_dump(exclude={"job": {"description"}}), indent=2), encoding="utf-8"
    )
    (folder / "README.txt").write_text(
        f"{job.title} @ {job.company}\n{job.url}\n\nReview everything, then apply yourself.\n"
        "JobHunter never submits applications.\n",
        encoding="utf-8",
    )
    return folder
