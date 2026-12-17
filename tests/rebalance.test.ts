import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { driftReport, planRebalance, productScore } from '../src/lib/robo/rebalance';
import type { Asset, RoboIndex, ScoreDoc } from '../src/lib/robo/types';

const index = JSON.parse(readFileSync(new URL('../public/robo/index.json', import.meta.url), 'utf8')) as RoboIndex;
const doc = (s: number) =>
  JSON.parse(readFileSync(new URL(`../public/robo/score/${String(s).padStart(2, '0')}.json`, import.meta.url), 'utf8')) as ScoreDoc;

const assets: Asset[] = [
  { ticker: 'A', name: 'A', role: '', price: 100 },
  { ticker: 'B', name: 'B', role: '', price: 50 },
];
const opts = { minTradeWeight: 0.005, costBps: 10 };

describe('productScore', () => {
  it('rounds half up, like backtest/robo/profile.py', () => {
    expect(productScore(7.5)).toBe(8);
    expect(productScore(7.49)).toBe(7);
    expect(productScore(-3)).toBe(0);
    expect(productScore(100.4)).toBe(100);
  });
});

describe('driftReport', () => {
  it('triggers at the band, not below it', () => {
    const t = { A: 0.6, B: 0.4 };
    expect(driftReport({ A: 6400, B: 3600 }, t, 0.05).triggered).toBe(false);
    expect(driftReport({ A: 6500, B: 3500 }, t, 0.05).triggered).toBe(true);
    expect(driftReport({}, t, 0.05).triggered).toBe(false);
  });
});

describe('planRebalance', () => {
  it('invests new cash to target with whole shares and never overspends', () => {
    const p = planRebalance({}, 100_000, { A: 0.6, B: 0.4 }, assets, opts);
    for (const t of p.trades) expect(Number.isInteger(t.shares)).toBe(true);
    expect(p.cashLeft).toBeGreaterThanOrEqual(0);
    const a = p.after.find((x) => x.ticker === 'A')!;
    expect(a.weight).toBeCloseTo(0.6, 2);
  });

  it('sells the overweight asset to fund the underweight one', () => {
    const p = planRebalance({ A: 8_000, B: 2_000 }, 0, { A: 0.6, B: 0.4 }, assets, opts);
    expect(p.trades.map((t) => `${t.side} ${t.ticker}`)).toEqual(['SELL A', 'BUY B']);
    expect(p.cashLeft).toBeGreaterThanOrEqual(0);
    expect(p.after.find((x) => x.ticker === 'B')!.weight).toBeCloseTo(0.4, 2);
  });

  it('leaves tiny differences alone', () => {
    const p = planRebalance({ A: 6_020, B: 3_980 }, 0, { A: 0.6, B: 0.4 }, assets, opts);
    expect(p.trades).toEqual([]);
  });
});

describe('published portfolios', () => {
  it('exist for every integer score, sum to 1 and stay within sigma* unless at the floor', () => {
    for (let s = 0; s <= 100; s++) {
      const d = doc(s);
      const sum = Object.values(d.current.weights).reduce((a, b) => a + b, 0);
      expect(sum).toBeCloseTo(1, 3);
      if (!d.current.at_min_variance) expect(d.current.exp_vol).toBeLessThanOrEqual(d.target_vol + 1e-4);
    }
  });

  it('takes more risk as the score rises', () => {
    const vols = [0, 25, 50, 75, 100].map((s) => doc(s).current.exp_vol);
    expect([...vols].sort((a, b) => a - b)).toEqual(vols);
  });

  it('uses the same policy numbers as the backtest config', () => {
    expect(index.policy.drift_band).toBe(0.05);
    expect(index.policy.calendar).toBe('quarterly');
  });
});
