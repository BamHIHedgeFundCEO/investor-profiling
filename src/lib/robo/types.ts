// Shapes of the files written by backtest/export_web.py into public/robo/.

export type Ticker = string;
export type Weights = Record<Ticker, number>;
export type Point = [date: string, value: number];

export interface BacktestMetrics {
  start: string;
  end: string;
  final_value: number;
  total_return: number;
  cagr: number;
  ann_vol: number;
  sharpe: number;
  max_drawdown: number;
  max_dd_trough: string;
  worst_year: number;
  costs_paid: number;
  turnover_per_year: number;
  n_trades: number;
}

export type TradeReason = 'initial' | 'quarterly_rebalance' | 'drift_band';

export interface Trade {
  signal_date: string;
  trade_date: string;
  ticker: Ticker;
  side: 'BUY' | 'SELL';
  shares: number;
  price: number;
  price_as_printed: number;
  shares_as_printed: number;
  notional: number;
  cost: number;
  weight_before: number;
  weight_target: number;
  weight_after: number;
  reason: TradeReason;
}

export interface Asset {
  ticker: Ticker;
  name: string;
  role: string;
  price: number;
}

export interface RoboIndex {
  as_of: string;
  next_review: string;
  risk_free: number;
  universe: Asset[];
  policy: {
    calendar: 'quarterly';
    drift_band: number;
    min_trade_weight: number;
    cost_bps: number;
    execution_lag_days: number;
  };
  backtest: { first_signal: string; end: string; initial_capital: number };
  benchmarks: Record<string, { weights: Weights; metrics: BacktestMetrics; equity: Point[] }>;
  /** investor type (zh) -> key in benchmarks: the stock/bond mix that type is compared with */
  type_benchmark: Record<string, string>;
  views: { name: string; available_from: string }[];
  /** Risk/return picture at as_of from the same BL estimate (total returns). */
  frontier: {
    as_of: string;
    rf: number;
    assets: { ticker: Ticker; vol: number; ret: number }[];
    risky: [vol: number, ret: number][];
    efficient: [vol: number, ret: number][];
    tangency: { vol: number; ret: number; weights: Weights };
  };
  provenance: { config_sha256: string; data_sha256: Record<string, string> };
}

export interface ScoreDoc {
  score: number;
  investor_type: string;
  target_vol: number;
  current: {
    as_of: string;
    weights: Weights;
    exp_return: number;
    exp_vol: number;
    range_2_in_3: [number, number];
    at_min_variance: boolean;
    view_set: string;
  };
  history: { signal_date: string; view_set: string; weights: Weights }[];
  backtest: { metrics: BacktestMetrics; yearly: Record<string, number>; equity: Point[] };
  trades: Trade[];
}
