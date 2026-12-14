"""Questionnaire score -> target volatility, read from the web app's own weights.json.

Using the same file the questionnaire uses means the two cannot disagree: change
target_vol.min/span there and the backtest follows.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WEIGHTS_JSON = REPO / "src" / "data" / "weights.json"
PROFILES_DIR = Path(__file__).resolve().parent.parent / "profiles"


@dataclass(frozen=True)
class Investor:
    id: str
    label: str
    score: float
    target_vol: float
    investor_type: str


def _weights() -> dict:
    return json.loads(WEIGHTS_JSON.read_text(encoding="utf-8"))


def target_vol(score: float) -> float:
    tv = _weights()["target_vol"]
    s = min(max(score, 0.0), 100.0)
    return tv["min"] + s / 100.0 * tv["span"]


def investor_type(score: float) -> str:
    for t in _weights()["investor_types"]:
        if t["lo"] <= score < t["hi"]:
            return t["zh"]
    raise ValueError(f"score {score} outside every investor_types band")


def from_config(cfg: dict) -> list[Investor]:
    out = [
        Investor(i["id"], i["label"], float(i["score"]), target_vol(float(i["score"])),
                 investor_type(float(i["score"])))
        for i in cfg["investors"]
    ]
    # Exports downloaded from the questionnaire's result page ("下載 JSON").
    for path in sorted(PROFILES_DIR.glob("*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        sl = rec["scoring_layer"]
        out.append(Investor(path.stem, f"問卷匯出：{path.stem}", float(sl["effective_risk"]),
                            float(sl["target_vol"]), investor_type(float(sl["effective_risk"]))))
    ids = [i.id for i in out]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate investor ids: {ids}")
    return out
