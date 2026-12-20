export const pct = (x: number, digits = 1) => `${(x * 100).toFixed(digits)}%`;
export const signedPct = (x: number, digits = 1) => `${x >= 0 ? '+' : ''}${(x * 100).toFixed(digits)}%`;
export const usd = (x: number, digits = 0) =>
  `US$${x.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;

export const REASON_LABELS: Record<string, string> = {
  initial: '首次買進',
  quarterly_rebalance: '季度檢查',
  drift_band: '跑掉太多，提早調整',
};

/** Stable colours per ticker, shared by every chart and table. */
export const TICKER_COLORS: Record<string, string> = {
  QQQ: '#1d4ed8',
  EWT: '#ea580c',
  UFO: '#7c3aed',
  NLR: '#0891b2',
  IEF: '#db2777',
  GLD: '#ca8a04',
  XLE: '#475569',
  CASH: '#a8a29e',
};

/** Cash is held as a balance, not as an ETF: it has no ticker of its own. */
export const CASH = 'CASH';
export const tickerLabel = (t: string) => (t === CASH ? '現金' : t);
