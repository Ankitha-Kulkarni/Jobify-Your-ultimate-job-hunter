from __future__ import annotations

import json

from .base import LLMClient


class MockClient(LLMClient):
    """Offline client for tests and for trying the pipeline without an API key.
    Pass `responses` (list) to script exact replies, in order."""

    def __init__(self, responses: list[str] | None = None):
        self.responses = list(responses or [])
        self.calls: list[tuple[str, str]] = []

    def generate(self, system: str, prompt: str) -> str:
        self.calls.append((system, prompt))
        if self.responses:
            return self.responses.pop(0)
        if "SCHEMA_NAME: ScoreResult" in prompt:
            return json.dumps(
                {
                    "sub_scores": {"skills_match": 4.2, "role_fit": 4.0, "logistics_fit": 4.5, "growth_interest": 4.0},
                    "matched_skills": ["python", "sql"],
                    "missing_skills": [],
                    "deal_breakers_hit": [],
                    "rationale": "[mock] Canned rationale. Set a real model in config.yaml.",
                }
            )
        return "[mock output] Configure a real model in config.yaml to generate content."
