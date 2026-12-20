"""Long-only portfolio optimisation (port of Assignment 3's optimize.py).

All solvers start from a deterministic x0 and use fixed tolerances, so the same
inputs always give the same weights.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize

VOL_TOL = 1e-4
_OPTS = {"ftol": 1e-12, "maxiter": 1000}


def _solve(objective, n: int, extra_cons=(), x0=None, max_weight: float = 1.0,
           allow_cash: bool = False) -> np.ndarray:
    """Long-only. Fully invested, or with allow_cash, sum(w) <= 1 and the rest is cash."""
    budget = ({"type": "ineq", "fun": lambda w: 1.0 - w.sum()} if allow_cash
              else {"type": "eq", "fun": lambda w: w.sum() - 1.0})
    cons = [budget, *extra_cons]
    x0 = np.full(n, 1.0 / n) if x0 is None else np.asarray(x0, dtype=float)
    res = minimize(objective, x0, method="SLSQP", bounds=[(0.0, max_weight)] * n,
                   constraints=cons, options=_OPTS)
    if not res.success:
        raise RuntimeError(f"optimiser failed: {res.message}")
    w = np.clip(res.x, 0.0, None)
    w[w < 1e-6] = 0.0
    if allow_cash and w.sum() < 1.0 - 1e-8:
        return w                       # the rest is cash
    return w / w.sum()                 # fully invested (solver noise at 1 removed)


def min_variance(cov: pd.DataFrame, max_weight: float = 1.0) -> pd.Series:
    S = cov.values
    w = _solve(lambda w: w @ S @ w, len(cov), max_weight=max_weight)
    return pd.Series(w, index=cov.index)


def vol(w: pd.Series, cov: pd.DataFrame) -> float:
    return float(np.sqrt(w.values @ cov.values @ w.values))


def max_return_at_vol(mu: pd.Series, cov: pd.DataFrame, target_vol: float,
                      max_weight: float = 1.0, allow_cash: bool = False) -> pd.Series:
    """Highest expected return with portfolio vol <= target_vol.

    Fully invested (allow_cash=False): the MVP if target_vol is below its vol.
    With allow_cash, mu must be EXCESS returns (cash: 0 excess, 0 vol) and the
    weights may sum to less than 1, the rest held in T-bills. Any target_vol is
    then reachable: below the tangency portfolio's vol the answer lies on the
    capital market line (tangency portfolio + cash), as in Tobin separation.
    """
    S, m = cov.values, mu.reindex(cov.index).values
    mvp = min_variance(cov, max_weight)
    if not allow_cash and target_vol <= vol(mvp, cov):
        return mvp
    cons = [{"type": "ineq", "fun": lambda w: target_vol**2 - w @ S @ w}]
    x0 = mvp.values
    if allow_cash and vol(mvp, cov) > target_vol:
        x0 = x0 * (target_vol / vol(mvp, cov))       # a feasible start: scaled-down MVP
    w = _solve(lambda w: -(w @ m), len(m), cons, x0=x0, max_weight=max_weight,
               allow_cash=allow_cash)
    out = pd.Series(w, index=cov.index)
    if vol(out, cov) > target_vol + VOL_TOL:
        raise RuntimeError(f"solution vol {vol(out, cov):.4f} > target {target_vol:.4f}")
    return out


def max_utility(mu: pd.Series, cov: pd.DataFrame, delta: float,
                max_weight: float = 1.0) -> pd.Series:
    """max mu'w - delta/2 w'Sw, long-only (Assignment 4's allocation rule)."""
    S, m = cov.values, mu.reindex(cov.index).values
    w = _solve(lambda w: -(w @ m) + 0.5 * delta * (w @ S @ w), len(m), max_weight=max_weight)
    return pd.Series(w, index=cov.index)
