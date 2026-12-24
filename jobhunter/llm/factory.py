from __future__ import annotations

from ..config import ModelCfg
from .base import LLMClient
from .litellm_client import LiteLLMClient
from .mock import MockClient


def get_client(cfg: ModelCfg) -> LLMClient:
    if cfg.model.startswith("mock"):
        return MockClient()
    return LiteLLMClient(cfg.model, cfg.temperature, cfg.api_key)
