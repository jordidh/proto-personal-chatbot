"""Loads the CV the assistant is allowed to answer from."""

from __future__ import annotations

from pathlib import Path


def load_cv(path: str) -> str:
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"CV file is empty: {path}")
    return text
