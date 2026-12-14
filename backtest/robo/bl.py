"""Black-Litterman with Idzorek-style confidences (as in Assignment 4).

All returns here are annualised EXCESS returns. Adding the same risk-free rate to
every asset does not change a fully-invested, long-only optimum, so the optimiser
can consume these directly.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Views:
    name: str
    P: pd.DataFrame          # k x n
    Q: pd.Series             # k, annual excess return of each view (decimal)
    confidence: pd.Series    # k, in (0, 1]


def implied_returns(cov: pd.DataFrame, w_mkt: pd.Series, delta: float) -> pd.Series:
    """Reverse optimisation: pi = delta * Sigma * w_mkt."""
    return delta * cov @ w_mkt.reindex(cov.index)


def omega(views: Views, cov: pd.DataFrame, tau: float) -> np.ndarray:
    """omega_k = (1 - c_k) / c_k * p_k (tau Sigma) p_k'. c=1 -> certain, c->0 -> ignored."""
    P = views.P[cov.index].values
    c = views.confidence.values
    if np.any(c <= 0) or np.any(c > 1):
        raise ValueError("confidence must be in (0, 1]")
    var = np.einsum("ij,jk,ik->i", P, tau * cov.values, P)
    return np.diag((1.0 - c) / c * var)


def posterior(pi: pd.Series, cov: pd.DataFrame, views: Views | None, tau: float) -> pd.Series:
    """mu_BL = [(tS)^-1 + P'O^-1P]^-1 [(tS)^-1 pi + P'O^-1 Q]; no views -> pi."""
    if views is None or len(views.Q) == 0:
        return pi.copy()
    tS = tau * cov.values
    P = views.P[cov.index].values
    Q = views.Q.values
    Om = omega(views, cov, tau)
    # Solve in the numerically stable "update" form; identical to the formula above
    # and still valid when some confidence is exactly 1 (Omega singular).
    M = P @ tS @ P.T + Om
    mu = pi.values + tS @ P.T @ np.linalg.solve(M, Q - P @ pi.values)
    return pd.Series(mu, index=cov.index)


def views_at(cfg_views: list[dict], date: pd.Timestamp, tickers: list[str]) -> Views | None:
    """Latest vintage available on `date`; None before the first one (prior only)."""
    usable = [v for v in cfg_views if pd.Timestamp(v["available_from"]) <= date]
    if not usable:
        return None
    v = max(usable, key=lambda x: pd.Timestamp(x["available_from"]))
    f = v["forecasts_pct"]
    rows, q, c = [], [], []
    for r in v["relative"]:
        p = pd.Series(0.0, index=tickers)
        p[r["long"]], p[r["short"]] = 1.0, -1.0
        rows.append(p)
        q.append((f[r["long"]] - f[r["short"]]) / 100.0)
        c.append(r["confidence"])
    idx = [f"{r['long']}-{r['short']}" for r in v["relative"]]
    return Views(v["name"], pd.DataFrame(rows, index=idx), pd.Series(q, index=idx),
                 pd.Series(c, index=idx))
