"""One command, same numbers every time.

    python run_backtest.py              # -> outputs/
    python run_backtest.py --no-plot

Writes:
    outputs/trades.csv       every fill: date, ticker, side, shares, price, cost, reason
    outputs/weights.csv      target weights chosen at each signal date (+ ex-ante vol)
    outputs/equity.csv       daily portfolio value of every investor x strategy
    outputs/metrics.csv      performance table
    outputs/yearly.csv       calendar-year returns
    outputs/run_manifest.json  config hash, data hashes, package versions
    outputs/*.png            charts
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import yaml

from robo import data, engine, metrics, profile

HERE = Path(__file__).parent
OUT = HERE / "outputs"


def load_config(path: Path = HERE / "config.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def run(cfg: dict) -> dict[str, pd.DataFrame]:
    md = data.load(cfg)
    investors = profile.from_config(cfg)
    ann = cfg["model"]["annualization"]

    results: list[tuple[str, str, str, float | None, engine.Result]] = []
    for inv in investors:
        for strat in cfg["strategies"]:
            results.append((inv.id, inv.label, strat, inv.target_vol,
                            engine.run_one(md, cfg, inv, strat)))
    for name, spec in cfg["benchmarks"].items():
        w = engine.market_weights(cfg) if spec == "market_weights" else spec
        results.append(("benchmark", name, name, None,
                        engine.run_one(md, cfg, None, name, fixed=w)))

    rows, equity, trades, decisions, yearly = [], {}, [], [], {}
    inv_by_id = {i.id: i for i in investors}
    for inv_id, label, strat, tv, r in results:
        key = f"{inv_id}|{strat}"
        m = metrics.summarize(r.equity, md.rf_daily, ann, r.costs, r.traded_notional,
                              len(r.trades))
        inv = inv_by_id.get(inv_id)
        rows.append({
            "investor": inv_id, "label": label, "strategy": strat,
            "score": inv.score if inv else None,
            "investor_type": inv.investor_type if inv else None,
            "target_vol": round(tv, 4) if tv is not None else None,
            **m,
            "vol_minus_target": round(m["ann_vol"] - tv, 4) if tv is not None else None,
        })
        equity[key] = r.equity
        yearly[key] = metrics.calendar_returns(r.equity)
        trades += r.trades
        decisions += r.decisions

    return {
        "metrics": pd.DataFrame(rows),
        "equity": pd.DataFrame(equity),
        "trades": pd.DataFrame(trades),
        "weights": pd.DataFrame(decisions),
        "yearly": pd.DataFrame(yearly).T.rename_axis("series"),
        "_hashes": md.hashes,
    }


def write(out: dict, cfg: dict, cfg_text: str) -> None:
    OUT.mkdir(exist_ok=True)
    out["metrics"].to_csv(OUT / "metrics.csv", index=False)
    out["equity"].round(2).to_csv(OUT / "equity.csv", index_label="date")
    out["trades"].to_csv(OUT / "trades.csv", index=False)
    out["weights"].to_csv(OUT / "weights.csv", index=False)
    out["yearly"].round(4).to_csv(OUT / "yearly.csv")
    manifest = {
        "config_sha256": hashlib.sha256(cfg_text.encode("utf-8")).hexdigest(),
        "data_sha256": out["_hashes"],
        "python": platform.python_version(),
        "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
        "outputs_sha256": {
            f: hashlib.sha256((OUT / f).read_bytes()).hexdigest()
            for f in ["metrics.csv", "equity.csv", "trades.csv", "weights.csv", "yearly.csv"]
        },
    }
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def plot(out: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    for f in ["Noto Sans CJK TC", "Microsoft JhengHei", "PingFang TC", "Heiti TC", "WenQuanYi Zen Hei"]:
        if any(f == x.name for x in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = f
            break
    plt.rcParams["axes.unicode_minus"] = False

    eq = out["equity"]
    m = out["metrics"].set_index(["investor", "strategy"])
    reps = ["conservative", "mod_conserv", "balanced", "growth", "aggressive"]
    colors = ["#1f4e79", "#2e75b6", "#70ad47", "#ed7d31", "#c00000"]

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), sharey=True)
    for ax, strat in zip(axes, ["bl", "mvo"]):
        for inv, c in zip(reps, colors):
            k = f"{inv}|{strat}"
            if k in eq:
                s = eq[k] / eq[k].iloc[0]
                ax.plot(s.index, s, color=c, lw=1.4,
                        label=f"{m.loc[(inv, strat), 'label']}  σ*={m.loc[(inv, strat), 'target_vol']:.1%}")
        for b, st in [("benchmark|60/40", "--"), ("benchmark|market", ":")]:
            if b in eq:
                ax.plot(eq.index, eq[b] / eq[b].iloc[0], color="grey", ls=st, lw=1,
                        label=b.split("|")[1])
        ax.set_title("Black–Litterman" if strat == "bl" else "MVO（歷史平均）")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, loc="upper left")
    axes[0].set_ylabel("淨值（期初 = 1）")
    fig.suptitle("Walk-forward 回測：每季再平衡、10 bps 成本")
    fig.tight_layout()
    fig.savefig(OUT / "equity_curves.png", dpi=150)
    plt.close(fig)

    # Target-vol compliance: realised vol vs the sigma* the questionnaire promised.
    mm = out["metrics"].dropna(subset=["target_vol"])
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    for strat, mk in [("bl", "o"), ("mvo", "s")]:
        d = mm[mm.strategy == strat]
        ax.scatter(d.target_vol, d.ann_vol, marker=mk, label=strat.upper())
    lim = [0.04, max(0.2, float(mm.ann_vol.max()) + 0.01)]
    ax.plot(lim, lim, color="grey", lw=1, ls="--", label="實現 = 目標")
    ax.set_xlabel("問卷目標波動 σ*")
    ax.set_ylabel("回測實現波動")
    ax.set_title("風險承諾有沒有守住")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "vol_compliance.png", dpi=150)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-plot", action="store_true")
    args = ap.parse_args()
    cfg_text = (HERE / "config.yaml").read_text(encoding="utf-8")
    cfg = yaml.safe_load(cfg_text)
    out = run(cfg)
    write(out, cfg, cfg_text)
    if not args.no_plot:
        plot(out)
    cols = ["label", "strategy", "target_vol", "total_return", "cagr", "ann_vol", "sharpe",
            "max_drawdown", "turnover_per_year", "n_trades"]
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(out["metrics"][cols].to_string(index=False))
    print(f"\n{len(out['trades'])} trades -> {OUT / 'trades.csv'}")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    main()
