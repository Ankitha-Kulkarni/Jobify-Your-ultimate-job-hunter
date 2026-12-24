from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel

from .models import Profile


class ModelCfg(BaseModel):
    model: str = "mock"
    temperature: float = 0.2
    max_context_chars: int = 12000
    api_key: Optional[str] = None  # prefer env vars; mainly used by the web UI


class LLMCfg(BaseModel):
    scoring: ModelCfg = ModelCfg()
    writing: ModelCfg = ModelCfg()


class Weights(BaseModel):
    skills_match: float = 0.40
    role_fit: float = 0.20
    logistics_fit: float = 0.20
    growth_interest: float = 0.20


class ScoringCfg(BaseModel):
    apply_threshold: float = 4.0
    prefilter_min_overlap: float = 0.03
    weights: Weights = Weights()


class Config(BaseModel):
    llm: LLMCfg = LLMCfg()
    scoring: ScoringCfg = ScoringCfg()
    prompts_dir: Optional[str] = None


def load_config(path: str | Path | None) -> Config:
    if path is None or not Path(path).exists():
        return Config()
    return Config.model_validate(yaml.safe_load(Path(path).read_text()) or {})


def load_profile(path: str | Path) -> tuple[Profile, str]:
    """Return (profile, cv_text). cv_path is resolved relative to the profile file."""
    p = Path(path)
    profile = Profile.model_validate(yaml.safe_load(p.read_text()) or {})
    cv_file = Path(profile.cv_path)
    if not cv_file.is_absolute():
        cv_file = p.parent / cv_file
    return profile, read_cv(cv_file)


def read_cv(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"CV file not found: {path}")
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as e:  # pragma: no cover
            raise RuntimeError('PDF CVs need: pip install "jobhunter[pdf]"') from e
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(path)).pages)
    return path.read_text(encoding="utf-8")
