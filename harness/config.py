"""YAML config loading with `extends:` and dotted overrides (e.g. --set llm.backend=replay)."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml


def deep_merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load(path: str | Path, overrides: list[str] | None = None) -> dict[str, Any]:
    path = Path(path)
    data = yaml.safe_load(path.read_text()) or {}
    for parent in reversed(data.pop("extends", []) if isinstance(data.get("extends"), list) else
                           ([data.pop("extends")] if data.get("extends") else [])):
        data = deep_merge(load(path.parent / parent), data)
    for ov in overrides or []:
        key, _, raw = ov.partition("=")
        cur = data
        parts = key.split(".")
        for p in parts[:-1]:
            cur = cur.setdefault(p, {})
        cur[parts[-1]] = yaml.safe_load(raw)
    return data
