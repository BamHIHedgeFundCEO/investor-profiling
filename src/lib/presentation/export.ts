import type { ProfileRecord } from '../scoring/types';
import type { ScoreDoc } from '../robo/types';

/**
 * The portfolio the score maps to, as exported beside the profile. It is derived data
 * (a lookup into public/robo/), so it sits outside the ProfileRecord schema rather
 * than inside it, and an import of the record ignores it.
 */
export interface PortfolioExport {
  product_score: number;
  investor_type: string;
  as_of: string;
  next_review: string;
  target_vol: number;
  exp_return: number;
  exp_vol: number;
  weights: Record<string, number>; // includes CASH; sums to 1
  backtest: { start: string; end: string; cagr: number; max_drawdown: number; worst_year: number; sharpe: number };
}

export function portfolioExport(doc: ScoreDoc, nextReview: string): PortfolioExport {
  const m = doc.backtest.metrics;
  return {
    product_score: doc.score,
    investor_type: doc.investor_type,
    as_of: doc.current.as_of,
    next_review: nextReview,
    target_vol: doc.target_vol,
    exp_return: doc.current.exp_return,
    exp_vol: doc.current.exp_vol,
    weights: Object.fromEntries(Object.entries(doc.current.weights).filter(([, w]) => w > 0)),
    backtest: { start: m.start, end: m.end, cagr: m.cagr, max_drawdown: m.max_drawdown, worst_year: m.worst_year, sharpe: m.sharpe },
  };
}

export type ExportRecord = ProfileRecord & { portfolio?: PortfolioExport };

// Flattens nested data into "path,value" rows; arrays of primitives join with " | ".
export function flatten(value: unknown, prefix = '', out: [string, string][] = []): [string, string][] {
  if (value === null || typeof value !== 'object') {
    out.push([prefix, value === null || value === undefined ? '' : String(value)]);
  } else if (Array.isArray(value) && value.every((v) => v === null || typeof v !== 'object')) {
    out.push([prefix, value.join(' | ')]);
  } else {
    for (const [k, v] of Object.entries(value)) flatten(v, prefix ? `${prefix}.${k}` : k, out);
  }
  return out;
}

const csvCell = (s: string) => (/[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);

export function toCsv(profile: ExportRecord): string {
  const rows = [['field', 'value'], ...flatten(profile)];
  // BOM so Excel opens the Chinese text as UTF-8.
  return '﻿' + rows.map((r) => r.map(csvCell).join(',')).join('\r\n');
}

export function download(filename: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
