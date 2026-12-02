"""Config loading. Paths resolve from the repo root (nearest ancestor with pyproject.toml)."""
from dataclasses import dataclass
from pathlib import Path

import yaml


def repo_root() -> Path:
    for p in Path(__file__).resolve().parents:
        if (p / "pyproject.toml").exists():
            return p
    raise FileNotFoundError("pyproject.toml not found in any parent directory")


def load_config(name: str) -> dict:
    path = repo_root() / "config" / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open() as f:
        return yaml.safe_load(f)


@dataclass(frozen=True)
class Instrument:
    symbol: str
    base: str
    quote: str
    pip_size: float
    lot_step: int
    min_units: int


def load_instruments() -> dict[str, Instrument]:
    raw = load_config("instruments")
    return {s: Instrument(symbol=s, **spec) for s, spec in raw["instruments"].items()}
