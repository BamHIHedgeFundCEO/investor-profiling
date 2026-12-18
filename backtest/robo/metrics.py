from __future__ import annotations

import numpy as np
import pandas as pd


def calendar_returns(equity: pd.Series) -> pd.Series:
    """Return per calendar year; first/last years are partial (from start / to end)."""
    ye = equity.resample("YE").last()
    base = pd.concat([equity.iloc[:1], ye])
    out = base.pct_change().iloc[1:]
    out.index = out.index.year
    days = equity.groupby(equity.index.year).size()
    return out[days.reindex(out.index).fillna(0) >= 2]   # drop a lone start day


def summarize(equity: pd.Series, rf_daily: pd.Series, ann: int, costs: float,
              traded: float, n_trades: int) -> dict:
    r = equity.pct_change().dropna()
    ex = r - rf_daily.reindex(r.index).shift(1).fillna(0.0)
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    total = equity.iloc[-1] / equity.iloc[0] - 1
    dd = equity / equity.cummax() - 1
    trough = dd.idxmin()
    sd = ex.std(ddof=1)
    return {
        "start": equity.index[0].date().isoformat(),
        "end": equity.index[-1].date().isoformat(),
        "final_value": round(float(equity.iloc[-1]), 2),
        "total_return": round(float(total), 4),
        "cagr": round(float((1 + total) ** (1 / years) - 1), 4),
        "ann_vol": round(float(r.std(ddof=1) * np.sqrt(ann)), 4),
        "sharpe": round(float(ex.mean() / sd * np.sqrt(ann)), 3) if sd > 0 else float("nan"),
        "max_drawdown": round(float(dd.min()), 4),
        "max_dd_trough": trough.date().isoformat(),
        "worst_year": round(float(calendar_returns(equity).min()), 4),
        "costs_paid": round(costs, 2),
        "turnover_per_year": round(traded / float(equity.mean()) / years, 3),
        "n_trades": n_trades,
    }
