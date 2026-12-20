"""Pre-compute the robo-advisor's portfolios for the website.

The website is static (Vercel), so the optimiser runs here, once, and the browser
only looks up a file. One file per integer score 0-100:

    public/robo/index.json        universe, prices, rebalancing policy, benchmarks
    public/robo/score/NN.json     today's portfolio for score NN, its quarterly history,
                                  its walk-forward backtest and every trade

    python export_web.py          # ~2 minutes
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from robo import data, engine, metrics, profile  # noqa: E402

OUT = HERE.parent / "public" / "robo"

TRADE_FIELDS = ["signal_date", "trade_date", "ticker", "side", "shares", "price",
                "price_as_printed", "shares_as_printed", "notional", "cost",
                "weight_before", "weight_target", "weight_after", "reason"]


def weekly(equity: pd.Series) -> list[list]:
    """Friday closes (plus the first and last day) as [date, value-per-1]."""
    s = equity / equity.iloc[0]
    w = s.resample("W-FRI").last()
    w = pd.concat([s.iloc[:1], w, s.iloc[-1:]])
    w = w[~w.index.duplicated(keep="last")]
    w = w[w.index <= s.index[-1]]
    return [[d.date().isoformat(), round(float(v), 5)] for d, v in w.items()]


def pct(w: pd.Series) -> dict[str, float]:
    return {tk: round(float(x), 4) for tk, x in w.items()}


def next_quarter_end(d: pd.Timestamp) -> str:
    return (d + pd.offsets.QuarterEnd(1)).date().isoformat()


def frontier(md, cfg: dict, as_of: pd.Timestamp, est, rf: float) -> dict:
    """The picture behind every portfolio on the site, at as_of, from the same BL
    estimate the portfolios use. Returns are total (excess + rf) for display.

    risky:     the long-only frontier of the 7 ETFs alone (fully invested)
    efficient: what is reachable once cash is allowed: the capital market line from
               cash to the tangency portfolio, then the risky frontier beyond it
    """
    from robo import bl, optimize
    m = cfg["model"]
    pi = bl.implied_returns(est.cov, engine.market_weights(cfg), m["delta"])
    mu = bl.posterior(pi, est.cov, bl.views_at(cfg.get("views", []), as_of, cfg["universe"]), m["tau"])
    sd = pd.Series(np.sqrt(np.diag(est.cov.values)), index=est.cov.index)
    mvp = optimize.min_variance(est.cov)
    v_lo, v_hi = optimize.vol(mvp, est.cov), float(sd[mu.idxmax()])
    pt = lambda w: [round(optimize.vol(w, est.cov), 4), round(float(w @ mu) + rf, 4)]
    risky = [pt(optimize.max_return_at_vol(mu, est.cov, v)) for v in np.linspace(v_lo, v_hi, 36)]
    eff = [pt(optimize.max_return_at_vol(mu, est.cov, v, allow_cash=True))
           for v in np.linspace(0.0, v_hi, 46)[1:]]
    eff = [[0.0, round(rf, 4)], *eff]
    # Tangency: the fully-invested portfolio with the highest Sharpe on the frontier.
    cands = [optimize.max_return_at_vol(mu, est.cov, v) for v in np.linspace(v_lo, v_hi, 200)]
    tan = max(cands, key=lambda w: float(w @ mu) / optimize.vol(w, est.cov))
    return {
        "as_of": as_of.date().isoformat(),
        "rf": round(rf, 4),
        "assets": [{"ticker": tk, "vol": round(float(sd[tk]), 4), "ret": round(float(mu[tk]) + rf, 4)}
                   for tk in cfg["universe"]],
        "risky": risky,
        "efficient": eff,
        "tangency": {"vol": pt(tan)[0], "ret": pt(tan)[1], "weights": pct(tan)},
    }


def main() -> None:
    cfg_text = (HERE / "config.yaml").read_text(encoding="utf-8")
    cfg = yaml.safe_load(cfg_text)
    md = data.load(cfg)
    ann = cfg["model"]["annualization"]
    as_of = md.close.index[-1]
    rf_now = float(md.rf_daily.iloc[-1]) * ann
    est_now = engine.estimate(md.adj_close, as_of, cfg)
    rf_sig = engine.rf_at(md, as_of, cfg)

    (OUT / "score").mkdir(parents=True, exist_ok=True)
    cash_on = bool(cfg["model"].get("allow_cash"))

    # ── benchmarks ──
    benches = {}
    for name, spec in cfg["benchmarks"].items():
        w = engine.market_weights(cfg) if spec == "market_weights" else spec
        r = engine.run_one(md, cfg, None, name, fixed=w)
        benches[name] = {
            "weights": pct(pd.Series(w, dtype=float).reindex(cfg["universe"]).fillna(0)
                           / pd.Series(w, dtype=float).sum()),
            "metrics": metrics.summarize(r.equity, md.rf_daily, ann, r.costs, r.traded_notional,
                                         len(r.trades)),
            "equity": weekly(r.equity),
        }

    bt = cfg["backtest"]
    index = {
        "as_of": as_of.date().isoformat(),
        "next_review": next_quarter_end(as_of),
        "risk_free": round(rf_now, 4),
        "universe": [
            {"ticker": tk, **cfg["asset_info"][tk],
             "price": round(float(md.close.loc[as_of, tk]), 2)}
            for tk in cfg["universe"]
        ] + ([{"ticker": "CASH", **cfg["asset_info"]["CASH"], "price": 1.0}]
             if cfg["model"].get("allow_cash") else []),
        "policy": {
            "calendar": "quarterly",
            "drift_band": bt["drift_band"],
            "min_trade_weight": bt["min_trade_weight"],
            "cost_bps": bt["cost_bps"],
            "execution_lag_days": bt["execution_lag_days"],
        },
        "backtest": {"first_signal": bt["first_signal"], "end": bt["end"],
                     "initial_capital": bt["initial_capital"]},
        "benchmarks": benches,
        "type_benchmark": cfg["type_benchmark"],
        "frontier": frontier(md, cfg, as_of, est_now, rf_sig),
        "views": [{"name": v["name"], "available_from": v["available_from"]}
                  for v in cfg.get("views", [])],
        "provenance": {
            "config_sha256": hashlib.sha256(cfg_text.encode("utf-8")).hexdigest(),
            "data_sha256": md.hashes,
        },
    }

    for score in range(101):
        inv = profile.Investor(f"score_{score:02d}", f"{score} 分", float(score),
                               profile.target_vol(score), profile.investor_type(min(score, 100)))
        now = engine.decide("bl", inv, as_of, est_now, cfg, rf_sig)
        exp_total = now.exp_return + rf_now
        r = engine.run_one(md, cfg, inv, "bl")
        m = metrics.summarize(r.equity, md.rf_daily, ann, r.costs, r.traded_notional,
                              len(r.trades))
        doc = {
            "score": score,
            "investor_type": inv.investor_type,
            "target_vol": round(inv.target_vol, 4),
            "current": {
                "as_of": as_of.date().isoformat(),
                "weights": {**pct(now.weights), **({"CASH": round(now.cash, 4)} if cash_on else {})},
                "exp_return": round(exp_total, 4),
                "exp_vol": round(now.exp_vol, 4),
                # ~2 years in 3 land inside mean +/- 1 sd (normal approximation)
                "range_2_in_3": [round(exp_total - now.exp_vol, 4), round(exp_total + now.exp_vol, 4)],
                "at_min_variance": now.exp_vol > inv.target_vol + 1e-4,
                "view_set": now.view_set,
            },
            "history": [
                {"signal_date": d["signal_date"], "view_set": d["view_set"],
                 "weights": {tk: d[tk] for tk in cfg["universe"] + (["CASH"] if cash_on else [])}}
                for d in r.decisions
            ],
            "backtest": {
                "metrics": m,
                "yearly": {str(k): round(float(v), 4) for k, v in metrics.calendar_returns(r.equity).items()},
                "equity": weekly(r.equity),
            },
            "trades": [{k: t[k] for k in TRADE_FIELDS} for t in r.trades],
        }
        (OUT / "score" / f"{score:02d}.json").write_text(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"\r{score:3d}/100", end="", flush=True)

    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n",
                                    encoding="utf-8")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
