from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod

from pydantic import BaseModel, ValidationError


class LLMError(RuntimeError):
    pass


def extract_json(text: str) -> str:
    """Pull a JSON object out of a model reply (handles ``` fences and chatter)."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("no JSON object found in reply")
    return text[start : end + 1]


class LLMClient(ABC):
    """Providers implement only generate(). Structured output is handled here, once,
    so it behaves the same on every model (including local ones without JSON mode)."""

    @abstractmethod
    def generate(self, system: str, prompt: str) -> str: ...

    def generate_structured(self, system: str, prompt: str, schema: type[BaseModel], retries: int = 2):
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        base = (
            f"{prompt}\n\nSCHEMA_NAME: {schema.__name__}\n"
            "Respond with ONLY a JSON object that matches this JSON Schema. "
            "No markdown fences, no commentary.\n"
            f"{schema_json}"
        )
        last_err = None
        for _ in range(retries + 1):
            full = base if last_err is None else (
                f"{base}\n\nYour previous reply was invalid ({last_err}). Return corrected JSON only."
            )
            raw = self.generate(system, full)
            try:
                return schema.model_validate_json(extract_json(raw))
            except (ValidationError, ValueError) as e:
                last_err = str(e).replace("\n", " ")[:400]
        raise LLMError(f"Model did not return valid {schema.__name__} JSON after {retries + 1} tries: {last_err}")
