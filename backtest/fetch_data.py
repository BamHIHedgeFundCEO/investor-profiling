"""Download the price snapshot ONCE and freeze it.

The backtest never touches the network. Yahoo revises adjusted prices after every
dividend and split, so re-downloading the same period later gives different numbers;
reproducibility therefore means "same frozen files", checked by SHA-256 in
data/MANIFEST.json.

    python fetch_data.py            # refuses to overwrite an existing snapshot
    python fetch_data.py --force    # deliberately take a new snapshot
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd
import yaml

HERE = Path(__file__).parent
DATA = HERE / "data"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    manifest_path = DATA / "MANIFEST.json"
    if manifest_path.exists() and not args.force:
        raise SystemExit("Snapshot already exists. Use --force to replace it (results will change).")

    import yfinance as yf  # only needed here

    cfg = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
    tickers = cfg["universe"]
    rf = cfg["data"]["risk_free_ticker"]
    start, end = cfg["data"]["download_start"], cfg["data"]["download_end"]

    raw = yf.download(tickers + [rf], start=start, end=end, auto_adjust=False,
                      actions=True, progress=False)

    DATA.mkdir(exist_ok=True)
    tables = {
        # Total-return series: used only to ESTIMATE mu and Sigma.
        "adj_close.csv": raw["Adj Close"][tickers],
        # Split-adjusted traded close: used to EXECUTE trades and value holdings.
        "close.csv": raw["Close"][tickers],
        # Cash distributions per share (dividends + capital-gain distributions), ex-date.
        "distributions.csv": raw["Dividends"][tickers].fillna(0)
        + (raw["Capital Gains"][tickers].fillna(0) if "Capital Gains" in raw else 0),
        "splits.csv": raw["Stock Splits"][tickers].fillna(0),
        # 13-week T-bill discount rate, percent p.a.
        "risk_free.csv": raw["Close"][[rf]].rename(columns={rf: "irx_pct"}),
    }
    for name, df in tables.items():
        df.index = pd.to_datetime(df.index).strftime("%Y-%m-%d")
        df.index.name = "date"
        df.round(6).to_csv(DATA / name, float_format="%.6f")

    manifest = {
        "source": "Yahoo Finance via yfinance",
        "yfinance_version": yf.__version__,
        "downloaded_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "request": {"tickers": tickers, "risk_free": rf, "start": start, "end_exclusive": end},
        "files": {name: sha256(DATA / name) for name in tables},
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
