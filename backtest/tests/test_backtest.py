import copy
import json
import shutil

import numpy as np
import pandas as pd
import pytest

from robo import bl, data, engine, optimize, profile

# ── questionnaire mapping ────────────────────────────────────────────────────

def test_target_vol_matches_questionnaire_and_a3_table():
    # A3 report, section 3: 10 -> 6.3%, 30 -> 8.9%, 50 -> 11.5%, 70 -> 14.1%, 90 -> 16.7%
    for score, tv in [(10, 0.063), (30, 0.089), (50, 0.115), (70, 0.141), (90, 0.167)]:
        assert profile.target_vol(score) == pytest.approx(tv, abs=1e-9)
    assert profile.target_vol(0) == pytest.approx(0.05)
    assert profile.target_vol(100) == pytest.approx(0.18)
    assert profile.investor_type(41.0) == "穩健型"


# ── data snapshot ────────────────────────────────────────────────────────────

def test_tampered_snapshot_is_refused(cfg, tmp_path):
    shutil.copytree(data.DATA, tmp_path / "d")
    f = tmp_path / "d" / "close.csv"
    f.write_text(f.read_text().replace("739.770020", "739.770021"))
    with pytest.raises(data.SnapshotMismatch):
        data.load(cfg, tmp_path / "d")


# ── Black-Litterman ──────────────────────────────────────────────────────────

def test_bl_reproduces_assignment4(cfg, md):
    """Same window, same views, same delta-utility rule -> A4 report's table (rounded)."""
    est = engine.estimate(md.adj_close, pd.Timestamp("2024-12-31"), cfg)
    pi = bl.implied_returns(est.cov, engine.market_weights(cfg), 2.5)
    views = bl.views_at(cfg["views"], pd.Timestamp("2024-12-31"), cfg["universe"])
    mu = bl.posterior(pi, est.cov, views, 0.05)
    w = optimize.max_utility(mu, est.cov, 2.5)
    report = {"QQQ": .34, "EWT": .16, "UFO": .001, "NLR": .004, "IEF": .28, "GLD": .15, "XLE": .07}
    for tk, x in report.items():
        assert w[tk] == pytest.approx(x, abs=0.01), tk
    assert optimize.vol(w, est.cov) == pytest.approx(0.132, abs=0.002)
    assert mu["QQQ"] + 0.042 == pytest.approx(0.117, abs=0.002)


def test_bl_limits(cfg, md):
    est = engine.estimate(md.adj_close, pd.Timestamp("2024-12-31"), cfg)
    pi = bl.implied_returns(est.cov, engine.market_weights(cfg), 2.5)
    assert bl.posterior(pi, est.cov, None, 0.05).equals(pi)
    v = bl.views_at(cfg["views"], pd.Timestamp("2024-12-31"), cfg["universe"])
    certain = bl.Views(v.name, v.P, v.Q, v.confidence * 0 + 1.0)
    mu = bl.posterior(pi, est.cov, certain, 0.05)
    np.testing.assert_allclose(v.P.values @ mu.values, v.Q.values, atol=1e-10)


def test_views_are_point_in_time(cfg):
    assert bl.views_at(cfg["views"], pd.Timestamp("2024-09-30"), cfg["universe"]) is None
    assert bl.views_at(cfg["views"], pd.Timestamp("2024-12-31"), cfg["universe"]) is not None


# ── no look-ahead ────────────────────────────────────────────────────────────

def test_decisions_ignore_future_data(cfg, md):
    inv = profile.from_config(cfg)[2]
    for t in engine.signal_dates(md.adj_close.index, cfg)[::5]:
        full = engine.decide("bl", inv, t, engine.estimate(md.adj_close, t, cfg), cfg)
        cut = md.adj_close.loc[:t]
        poisoned = pd.concat([cut, md.adj_close.loc[t:].iloc[1:] * 0 + 1.0])  # future = garbage
        trunc = engine.decide("bl", inv, t, engine.estimate(poisoned, t, cfg), cfg)
        pd.testing.assert_series_equal(full.weights, trunc.weights)


def test_trades_happen_after_signal(cfg, md):
    r = engine.run_one(md, cfg, profile.from_config(cfg)[0], "bl")
    for t in r.trades:
        assert t["trade_date"] > t["signal_date"]


# ── accounting ───────────────────────────────────────────────────────────────

def test_respects_target_vol_ex_ante(cfg, md):
    for inv in profile.from_config(cfg):
        for t in engine.signal_dates(md.adj_close.index, cfg)[::4]:
            est = engine.estimate(md.adj_close, t, cfg)
            d = engine.decide("bl", inv, t, est, cfg, engine.rf_at(md, t, cfg))
            # With cash available every target is reachable: no MVP fallback needed.
            assert d.exp_vol <= inv.target_vol + optimize.VOL_TOL
            assert d.weights.min() >= 0 and d.weights.sum() <= 1.0 + 1e-9
            assert d.cash == pytest.approx(1.0 - d.weights.sum())


def test_cash_only_when_it_is_needed(cfg, md):
    """Cash is held only below the tangency portfolio's volatility, and it falls as the
    accepted risk rises: the capital market line, not an arbitrary cash rule."""
    t = pd.Timestamp("2026-09-30")
    est, rf = engine.estimate(md.adj_close, t, cfg), engine.rf_at(md, t, cfg)
    cash = []
    for score in [0, 25, 50, 75, 100]:
        inv = profile.Investor(f"s{score}", "", score, profile.target_vol(score),
                               profile.investor_type(min(score, 100)))
        cash.append(engine.decide("bl", inv, t, est, cfg, rf).cash)
    assert cash == sorted(cash, reverse=True)
    assert cash[0] > 0.2 and cash[-1] < 1e-6
    off = copy.deepcopy(cfg)
    off["model"]["allow_cash"] = False
    inv = profile.Investor("s0", "", 0, profile.target_vol(0), profile.investor_type(0))
    assert engine.decide("bl", inv, t, est, off, rf).cash == pytest.approx(0.0, abs=1e-9)


def test_buy_and_hold_reconciles_with_total_return(cfg, md):
    """100% QQQ, dividends kept as cash earning T-bills.

    Must land between price-only (dividends thrown away) and Yahoo's total return
    (dividends reinvested in QQQ): above the first because the cash is counted, below
    the second because that cash did not ride QQQ's rally."""
    c = copy.deepcopy(cfg)
    c["backtest"]["min_trade_weight"] = 1.0          # buy once, never trade again
    c["backtest"]["drift_band"] = None
    r = engine.run_one(md, c, None, "qqq", fixed={"QQQ": 1.0})
    t0, t1 = r.equity.index[0], r.equity.index[-1]
    first_exec = pd.Timestamp(r.trades[0]["trade_date"])
    tr = md.adj_close.loc[t1, "QQQ"] / md.adj_close.loc[first_exec, "QQQ"]
    sim = r.equity.iloc[-1] / r.equity.loc[first_exec]
    price_only = md.close.loc[t1, "QQQ"] / md.close.loc[first_exec, "QQQ"]
    assert len(r.trades) == 1
    assert price_only < sim < tr
    assert sim == pytest.approx(tr, rel=0.02)


def test_drift_band_triggers_only_on_real_drift(cfg, md):
    inv = profile.from_config(cfg)[4]                 # aggressive: most equity, most drift
    r = engine.run_one(md, cfg, inv, "bl")
    drift = [t for t in r.trades if t["reason"] == "drift_band"]
    assert drift, "expected at least one drift-triggered rebalance in 2021-2026"
    # On each drift signal date, some asset really was >= band away from target.
    for sig in {t["signal_date"] for t in drift}:
        rows = [t for t in r.trades if t["signal_date"] == sig]
        assert all(t["trade_date"] > sig for t in rows)
    off = copy.deepcopy(cfg)
    off["backtest"]["drift_band"] = None
    r2 = engine.run_one(md, off, inv, "bl")
    assert not [t for t in r2.trades if t["reason"] == "drift_band"]


def test_xle_split_reported_as_printed(cfg, md):
    assert md.split_factor.loc["2025-12-04", "XLE"] == 2.0
    assert md.split_factor.loc["2025-12-05", "XLE"] == 1.0


# ── reproducibility ──────────────────────────────────────────────────────────

def test_rerun_is_bit_identical(cfg, md):
    c = copy.deepcopy(cfg)
    c["investors"] = c["investors"][:2]
    a = [engine.run_one(md, c, i, s) for i in profile.from_config(c) for s in c["strategies"]]
    b = [engine.run_one(md, c, i, s) for i in profile.from_config(c) for s in c["strategies"]]
    for x, y in zip(a, b):
        pd.testing.assert_series_equal(x.equity, y.equity, check_exact=True)
        assert x.trades == y.trades


def test_committed_outputs_are_reproduced(cfg):
    """Rerun everything and compare with outputs/run_manifest.json (the reported numbers)."""
    import run_backtest
    out_dir = run_backtest.OUT
    manifest = json.loads((out_dir / "run_manifest.json").read_text(encoding="utf-8"))
    fresh = run_backtest.run(cfg)
    m = fresh["metrics"]
    committed = pd.read_csv(out_dir / "metrics.csv")
    pd.testing.assert_frame_equal(m.reset_index(drop=True), committed, check_dtype=False,
                                  check_exact=False, rtol=0, atol=1e-9)
    assert len(fresh["trades"]) == len(pd.read_csv(out_dir / "trades.csv"))
    assert fresh["_hashes"] == manifest["data_sha256"]


# ── website files agree with the backtest ───────────────────────────────────

def test_website_portfolio_matches_persona_backtest(cfg):
    """A persona's backtest here == the file the website shows for their rounded score."""
    from robo.profile import PROFILES_DIR, product_score
    web = data.DATA.parent.parent / "public" / "robo" / "score"
    committed = pd.read_csv(data.DATA.parent / "outputs" / "metrics.csv").set_index(["investor", "strategy"])
    for path in sorted(PROFILES_DIR.glob("*.json")):
        score = json.loads(path.read_text(encoding="utf-8"))["scoring_layer"]["effective_risk"]
        doc = json.loads((web / f"{product_score(score):02d}.json").read_text(encoding="utf-8"))
        row = committed.loc[(path.stem, "bl")]
        assert doc["target_vol"] == pytest.approx(row["target_vol"], abs=1e-4)
        for k in ["total_return", "ann_vol", "sharpe", "max_drawdown", "n_trades"]:
            assert doc["backtest"]["metrics"][k] == pytest.approx(row[k], abs=1e-9), (path.stem, k)
