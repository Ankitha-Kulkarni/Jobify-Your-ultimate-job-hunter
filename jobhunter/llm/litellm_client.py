from __future__ import annotations

from .base import LLMClient, LLMError


class LiteLLMClient(LLMClient):
    """One adapter for 100+ providers via LiteLLM.
    Model strings: anthropic/claude-sonnet-4-6, openai/gpt-4o, gemini/..., ollama/llama3.1"""

    def __init__(self, model: str, temperature: float = 0.2, api_key: str | None = None):
        self.model = model
        self.temperature = temperature
        self.api_key = api_key

    def generate(self, system: str, prompt: str) -> str:
        try:
            import litellm
        except ImportError as e:  # pragma: no cover
            raise LLMError("litellm is not installed: pip install litellm") from e
        try:
            extra = {"api_key": self.api_key} if self.api_key else {}
            resp = litellm.completion(
                model=self.model,
                temperature=self.temperature,
                **extra,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            )
        except Exception as e:  # provider errors vary widely
            raise LLMError(f"LLM call failed for {self.model}: {e}") from e
        return resp.choices[0].message.content or ""
