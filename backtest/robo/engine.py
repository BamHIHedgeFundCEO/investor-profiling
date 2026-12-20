"""Walk-forward backtest: estimate on data up to t, trade on t+1, keep a trade log.

Timeline for every rebalance:
    signal date t (quarter-end close) -> estimate mu, Sigma with returns <= t
    execution date t+1 close          -> trade whole shares, pay cost_bps
Holdings are valued at the split-adjusted close; cash distributions land in cash on
the ex-date and cash earns the T-bill rate. Nothing after t can reach the weights
chosen at t (tests/test_no_lookahead.py checks this by truncating the data).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import bl, optimize
from .data import MarketData
from .profile import Investor


# ── schedule ─────────────────────────────────────────────────────────────────

def signal_dates(index: pd.DatetimeIndex, cfg: dict) -> list[pd.Timestamp]:
    bt = cfg["backtest"]
    if bt["rebalance"] != "quarterly":
        raise ValueError("only quarterly rebalancing is implemented")
    first, end = pd.Timestamp(bt["first_signal"]), pd.Timestamp(bt["end"])
    s = pd.Series(index, index=index)
    q_ends = s.groupby(index.to_period("Q")).max()
    lag = bt["execution_lag_days"]
    out = []
    for t in q_ends:
        pos = index.get_loc(t)
        if t >= first and pos + lag < len(index) and index[pos + lag] <= end:
            out.append(t)
    if not out:
        raise ValueError("no rebalance dates in range")
    return out


def execution_date(index: pd.DatetimeIndex, t: pd.Timestamp, lag: int) -> pd.Timestamp:
    return index[index.get_loc(t) + lag]


# ── estimation & target weights ──────────────────────────────────────────────

@dataclass(frozen=True)
class Estimate:
    mu_hist: pd.Series   # annualised arithmetic mean of daily returns
    cov: pd.DataFrame    # annualised
    n_obs: int


def estimate(adj_close: pd.DataFrame, t: pd.Timestamp, cfg: dict) -> Estimate:
    bt, ann = cfg["backtest"], cfg["model"]["annualization"]
    rets = adj_close.loc[:t].pct_change().iloc[1:]
    if bt["window"] == "rolling":
        rets = rets.iloc[-bt["rolling_days"]:]
    if len(rets) < bt["min_history_days"]:
        raise ValueError(f"{t.date()}: only {len(rets)} return days < min_history_days")
    return Estimate(rets.mean() * ann, rets.cov() * ann, len(rets))


def market_weights(cfg: dict) -> pd.Series:
    w = pd.Series(cfg["model"]["market_weights"], dtype=float)[cfg["universe"]]
    return w / w.sum()


@dataclass(frozen=True)
class Decision:
    weights: pd.Series    # ETFs only; 1 - sum(weights) is held as cash (T-bills)
    exp_return: float     # ex-ante, annual, in excess of the T-bill rate
    exp_vol: float
    view_set: str

    @property
    def cash(self) -> float:
        return max(0.0, 1.0 - float(self.weights.sum()))


def decide(strategy: str, investor: Investor | None, t: pd.Timestamp, est: Estimate,
           cfg: dict, rf: float = 0.0) -> Decision:
    """rf: annualised T-bill rate known at t. BL returns are already excess returns;
    the historical means are turned into excess returns by subtracting rf, so cash
    (0 excess, 0 vol) competes with the ETFs on the same footing."""
    m, tickers = cfg["model"], cfg["universe"]
    if strategy == "mvo":
        mu, views_name = est.mu_hist - rf, "-"
    elif strategy == "bl":
        pi = bl.implied_returns(est.cov, market_weights(cfg), m["delta"])
        views = bl.views_at(cfg.get("views", []), t, tickers)
        mu = bl.posterior(pi, est.cov, views, m["tau"])
        views_name = views.name if views else "prior only"
    else:
        raise ValueError(f"unknown strategy {strategy}")
    w = optimize.max_return_at_vol(mu, est.cov, investor.target_vol, m["max_weight"],
                                   allow_cash=m.get("allow_cash", False))
    return Decision(w, float(w @ mu), optimize.vol(w, est.cov), views_name)


def fixed_decision(weights: dict | pd.Series, est: Estimate, cfg: dict,
                   rf: float = 0.0) -> Decision:
    w = pd.Series(weights, dtype=float).reindex(cfg["universe"]).fillna(0.0)
    w = w / w.sum()
    return Decision(w, float(w @ (est.mu_hist - rf)), optimize.vol(w, est.cov), "fixed")


def rf_at(md: MarketData, t: pd.Timestamp, cfg: dict) -> float:
    """Annualised T-bill rate on the signal date (known at the close of t)."""
    return float(md.rf_daily.loc[:t].iloc[-1]) * cfg["model"]["annualization"]


# ── simulation ───────────────────────────────────────────────────────────────

@dataclass
class Result:
    equity: pd.Series
    trades: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    costs: float = 0.0
    traded_notional: float = 0.0


def _rebalance(shares: pd.Series, cash: float, price: pd.Series, target: pd.Series,
               cfg: dict) -> tuple[pd.Series, float, pd.Series, float]:
    """Return new shares, new cash, share deltas, cost. Whole shares, cash never < 0."""
    rate = cfg["backtest"]["cost_bps"] / 1e4
    min_dw = cfg["backtest"]["min_trade_weight"]
    nav = cash + float(shares @ price)
    cur_w = shares * price / nav
    trade_mask = (target - cur_w).abs() >= min_dw

    est_cost = rate * float(((target - cur_w).abs() * nav)[trade_mask].sum())
    investable = nav - est_cost
    new = shares.copy()
    for tk in target.index[trade_mask]:
        new[tk] = math.floor(target[tk] * investable / price[tk])

    def cash_after(n: pd.Series) -> tuple[float, float]:
        d = n - shares
        cost = rate * float((d.abs() * price).sum())
        return cash - float(d @ price) - cost, cost

    left, cost = cash_after(new)
    # Rare: untraded positions sitting above target can leave buys unfunded.
    while left < -1e-9:
        d = new - shares
        buys = (d.clip(lower=0) * price)
        tk = buys.idxmax()
        if buys[tk] <= 0:
            raise RuntimeError("cannot fund rebalance")
        new[tk] -= 1
        left, cost = cash_after(new)
    return new, left, new - shares, cost


def simulate(decisions: dict[pd.Timestamp, Decision], md: MarketData, cfg: dict,
             investor_id: str, strategy: str) -> Result:
    """Two rebalancing triggers, both decided on a close and executed on the next one:

    1. calendar  - each quarter-end signal brings a NEW target (re-estimated weights);
    2. drift     - between signals, if any asset drifts >= drift_band away from the
                   CURRENT target, trade back to it (no re-estimation, same weights).
    """
    bt = cfg["backtest"]
    band = bt.get("drift_band")
    idx = md.close.index
    lag = bt["execution_lag_days"]
    signals = sorted(decisions)
    end = pd.Timestamp(bt["end"])
    # exec date -> (signal date, decision, reason)
    pending: dict[pd.Timestamp, tuple[pd.Timestamp, Decision, str]] = {
        execution_date(idx, t, lag): (t, decisions[t],
                                      "initial" if i == 0 else "quarterly_rebalance")
        for i, t in enumerate(signals)
    }
    days = idx[(idx >= signals[0]) & (idx <= end)]

    shares = pd.Series(0, index=md.close.columns, dtype="int64")
    cash = float(bt["initial_capital"])
    res = Result(equity=pd.Series(index=days, dtype=float))
    target: Decision | None = None
    prev = None
    for d in days:
        if prev is not None:
            cash *= 1.0 + float(md.rf_daily[prev])
            cash += float(shares @ md.distributions.loc[d])
        price = md.close.loc[d]
        if d in pending:
            t, dec, reason = pending.pop(d)
            target = dec
            before = shares * price / (cash + float(shares @ price))
            shares, cash, delta, cost = _rebalance(shares, cash, price, dec.weights, cfg)
            res.costs += cost
            nav_after = cash + float(shares @ price)
            for tk in delta.index[delta != 0]:
                n = int(delta[tk])
                notional = abs(n) * float(price[tk])
                res.traded_notional += notional
                res.trades.append({
                    "investor": investor_id, "strategy": strategy,
                    "signal_date": t.date().isoformat(), "trade_date": d.date().isoformat(),
                    "ticker": tk, "side": "BUY" if n > 0 else "SELL", "shares": abs(n),
                    "price": round(float(price[tk]), 4), "notional": round(notional, 2),
                    # Same fill in the units quoted on the day (before later splits).
                    "price_as_printed": round(float(price[tk] * md.split_factor.loc[d, tk]), 4),
                    "shares_as_printed": round(abs(n) / float(md.split_factor.loc[d, tk]), 4),
                    "cost": round(notional * bt["cost_bps"] / 1e4, 2),
                    "weight_before": round(float(before[tk]), 4),
                    "weight_target": round(float(dec.weights[tk]), 4),
                    "weight_after": round(float(shares[tk] * price[tk] / nav_after), 4),
                    "reason": reason, "view_set": dec.view_set,
                })
        nav = cash + float(shares @ price)
        res.equity[d] = nav

        # Drift check on today's close; trade tomorrow unless something is already due.
        if band and target is not None:
            pos = idx.get_loc(d)
            nxt = idx[pos + lag] if pos + lag < len(idx) else None
            if nxt is not None and nxt <= end and nxt not in pending:
                drift = float(((shares * price / nav) - target.weights).abs().max())
                if drift >= band:
                    pending[nxt] = (d, target, "drift_band")
        prev = d

    for t in signals:
        dec = decisions[t]
        res.decisions.append({
            "investor": investor_id, "strategy": strategy, "signal_date": t.date().isoformat(),
            "exp_return": round(dec.exp_return, 6), "exp_vol": round(dec.exp_vol, 6),
            "view_set": dec.view_set,
            **{tk: round(float(w), 6) for tk, w in dec.weights.items()},
            "CASH": round(dec.cash, 6),
        })
    return res


def run_one(md: MarketData, cfg: dict, investor: Investor | None, strategy: str,
            fixed: dict | pd.Series | None = None) -> Result:
    decisions = {}
    for t in signal_dates(md.adj_close.index, cfg):
        est = estimate(md.adj_close, t, cfg)
        rf = rf_at(md, t, cfg)
        decisions[t] = (fixed_decision(fixed, est, cfg, rf) if fixed is not None
                        else decide(strategy, investor, t, est, cfg, rf))
    inv_id = investor.id if investor else "benchmark"
    return simulate(decisions, md, cfg, inv_id, strategy)
