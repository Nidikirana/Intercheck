"""Configuration loader for InterCheck.

Why this exists: centralizes pathlib-based resolution of config.yaml paths
across Windows and Linux environments without hardcoding working directories.
"""
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


def load_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load and return the parsed YAML configuration dictionary."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in config file: {path}")
    return data


def resolve_project_path(relative_or_abs: str | Path, root: Path = PROJECT_ROOT) -> Path:
    """Resolve a path from config.yaml relative to the project root."""
    candidate = Path(relative_or_abs)
    return candidate if candidate.is_absolute() else (root / candidate)
