from __future__ import annotations

from pathlib import Path

_DEFAULT_DIR = Path(__file__).parent / "prompts"


def load_prompt(name: str, override_dir: str | None = None) -> str:
    if override_dir:
        p = Path(override_dir) / f"{name}.md"
        if p.exists():
            return p.read_text(encoding="utf-8")
    return (_DEFAULT_DIR / f"{name}.md").read_text(encoding="utf-8")


def render(template: str, **values: str) -> str:
    out = template
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", v)
    return out
