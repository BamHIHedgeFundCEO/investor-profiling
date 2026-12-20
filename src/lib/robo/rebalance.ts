// The website's rebalancing rules: the same two triggers as the backtest engine
// (backtest/robo/engine.py), so what a user is told here is what was tested there.
//
//   1. calendar: every quarter-end the target itself is re-estimated;
//   2. drift:    between quarters, if any asset is >= drift_band away from target,
//                trade back to the current target.
// Trades smaller than min_trade_weight are skipped, and only whole shares are traded.
import type { Asset, Ticker, Weights } from './types';
import { CASH } from './format';

/** Portfolios exist for the integer scores 0–100; same half-up rule as the Python side. */
export function productScore(effectiveRisk: number): number {
  return Math.floor(Math.min(Math.max(effectiveRisk, 0), 100) + 0.5);
}

export interface DriftRow {
  ticker: Ticker;
  value: number;
  weight: number;
  target: number;
  drift: number; // weight - target
}

export interface DriftReport {
  total: number;
  rows: DriftRow[];
  maxDrift: number;
  triggered: boolean;
}

export function driftReport(values: Record<Ticker, number>, target: Weights, band: number): DriftReport {
  const tickers = Object.keys(target);
  const total = tickers.reduce((s, t) => s + Math.max(values[t] ?? 0, 0), 0);
  const rows = tickers.map((t) => {
    const value = Math.max(values[t] ?? 0, 0);
    const weight = total > 0 ? value / total : 0;
    return { ticker: t, value, weight, target: target[t] ?? 0, drift: weight - (target[t] ?? 0) };
  });
  // Like the engine: the band is checked on the ETFs; cash is whatever they leave.
  const maxDrift = rows.filter((r) => r.ticker !== CASH).reduce((m, r) => Math.max(m, Math.abs(r.drift)), 0);
  // Tolerance so that a drift of exactly the band (in float) still triggers.
  return { total, rows, maxDrift, triggered: total > 0 && maxDrift >= band - 1e-12 };
}

export interface PlannedTrade {
  ticker: Ticker;
  side: 'BUY' | 'SELL';
  shares: number;
  price: number;
  amount: number;
  cost: number;
}

export interface Plan {
  trades: PlannedTrade[];
  cashLeft: number;
  totalCost: number;
  after: { ticker: Ticker; value: number; weight: number; target: number }[];
}

/**
 * Turn current holdings (market value per ticker, in USD) plus any new cash into whole-share
 * orders that bring the portfolio back to `target`. Sells come first and fund the buys;
 * cash never goes negative.
 */
export function planRebalance(
  values: Record<Ticker, number>,
  newCash: number,
  target: Weights,
  assets: Asset[],
  opts: { minTradeWeight: number; costBps: number },
): Plan {
  const rate = opts.costBps / 1e4;
  const price = Object.fromEntries(assets.map((a) => [a.ticker, a.price]));
  // Cash is not traded in shares: it is the balance the ETF trades leave behind.
  const hasCash = CASH in target;
  const tickers = Object.keys(target).filter((t) => t !== CASH);
  // Fractional shares are fine for valuing what someone already holds.
  const held = Object.fromEntries(tickers.map((t) => [t, Math.max(values[t] ?? 0, 0) / price[t]!]));
  let cash = Math.max(newCash, 0) + Math.max(values[CASH] ?? 0, 0);
  const nav = cash + tickers.reduce((s, t) => s + held[t]! * price[t]!, 0);
  if (nav <= 0) return { trades: [], cashLeft: 0, totalCost: 0, after: [] };

  const curW = (t: Ticker) => (held[t]! * price[t]!) / nav;
  const trade = tickers.filter((t) => Math.abs((target[t] ?? 0) - curW(t)) >= opts.minTradeWeight);
  const estCost = rate * trade.reduce((s, t) => s + Math.abs((target[t] ?? 0) - curW(t)) * nav, 0);
  const investable = nav - estCost;

  const next: Record<Ticker, number> = { ...held };
  for (const t of trade) {
    const want = ((target[t] ?? 0) * investable) / price[t]!;
    // Whole-share orders only: never sell or buy past the target.
    const d = want - held[t]!;
    next[t] = held[t]! + (d >= 0 ? Math.floor(d + 1e-9) : -Math.floor(-d + 1e-9));
  }

  const settle = () => {
    let spend = 0;
    let cost = 0;
    for (const t of tickers) {
      const d = next[t]! - held[t]!;
      spend += d * price[t]!;
      cost += Math.abs(d) * price[t]! * rate;
    }
    return { left: cash - spend - cost, cost };
  };
  let { left, cost } = settle();
  // Untraded positions sitting above target can leave buys short of cash: trim buys.
  while (left < -1e-9) {
    const buys = tickers.filter((t) => next[t]! - held[t]! >= 1);
    if (!buys.length) break;
    const biggest = buys.reduce((a, b) => ((next[a]! - held[a]!) * price[a]! >= (next[b]! - held[b]!) * price[b]! ? a : b));
    next[biggest]! -= 1;
    ({ left, cost } = settle());
  }

  const trades: PlannedTrade[] = [];
  for (const t of tickers) {
    const d = next[t]! - held[t]!;
    if (Math.abs(d) < 1e-9) continue;
    const shares = Math.abs(d);
    trades.push({
      ticker: t,
      side: d > 0 ? 'BUY' : 'SELL',
      shares,
      price: price[t]!,
      amount: shares * price[t]!,
      cost: shares * price[t]! * rate,
    });
  }
  cash = left;
  const navAfter = cash + tickers.reduce((s, t) => s + next[t]! * price[t]!, 0);
  return {
    trades: trades.sort((a, b) => (a.side === b.side ? b.amount - a.amount : a.side === 'SELL' ? -1 : 1)),
    cashLeft: cash,
    totalCost: cost,
    after: [
      ...tickers.map((t) => ({
        ticker: t,
        value: next[t]! * price[t]!,
        weight: (next[t]! * price[t]!) / navAfter,
        target: target[t] ?? 0,
      })),
      ...(hasCash ? [{ ticker: CASH, value: cash, weight: cash / navAfter, target: target[CASH] ?? 0 }] : []),
    ],
  };
}
