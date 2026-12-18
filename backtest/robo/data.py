"""Load the frozen snapshot and refuse to run on anything else."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"


class SnapshotMismatch(RuntimeError):
    pass


@dataclass(frozen=True)
class MarketData:
    adj_close: pd.DataFrame      # total-return prices -> estimation only
    close: pd.DataFrame          # split-adjusted traded close -> execution & valuation
    distributions: pd.DataFrame  # cash per share on ex-date
    split_factor: pd.DataFrame   # product of splits AFTER each date (1.0 once none remain)
    rf_daily: pd.Series          # daily simple risk-free rate
    hashes: dict[str, str]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(data_dir: Path, name: str) -> pd.DataFrame:
    df = pd.read_csv(data_dir / name, index_col="date", parse_dates=["date"])
    return df.sort_index()


def load(cfg: dict, data_dir: Path = DATA) -> MarketData:
    manifest = json.loads((data_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    for name, expected in manifest["files"].items():
        actual = _sha256(data_dir / name)
        if actual != expected:
            raise SnapshotMismatch(f"{name}: sha256 {actual[:12]}… != manifest {expected[:12]}…")

    tickers = cfg["universe"]
    start = pd.Timestamp(cfg["data"]["sample_start"])
    adj = _read(data_dir, "adj_close.csv")[tickers].loc[start:]
    close = _read(data_dir, "close.csv")[tickers].loc[start:]
    dist = _read(data_dir, "distributions.csv")[tickers].loc[start:]
    splits = _read(data_dir, "splits.csv")[tickers].loc[start:].replace(0.0, 1.0)
    # Yahoo's close is back-adjusted for splits. price_as_printed = close * this factor.
    split_factor = splits[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    if adj.isna().any().any() or close.isna().any().any():
        bad = adj.columns[adj.isna().any()].tolist()
        raise ValueError(f"missing prices after sample_start for {bad}")

    irx = _read(data_dir, "risk_free.csv")["irx_pct"].reindex(adj.index).ffill()
    # ^IRX is a discount yield in percent p.a.; good enough as a daily cash rate.
    rf_daily = (irx.clip(lower=0) / 100.0) / cfg["model"]["annualization"]

    return MarketData(adj, close, dist, split_factor, rf_daily, dict(manifest["files"]))
