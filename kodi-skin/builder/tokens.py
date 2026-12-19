"""The numbers read from the original: colours, type and gradients."""
import json
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@cache
def tokens():
    return json.loads((ROOT / "reference/tokens.json").read_text())
