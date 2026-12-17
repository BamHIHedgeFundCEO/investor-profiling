<script setup lang="ts">
import { computed, ref } from 'vue';
import { use } from 'echarts/core';
import { LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import VChart from 'vue-echarts';
import 'vue-echarts/style.css';
import type { RoboIndex, ScoreDoc, TradeReason } from '../../lib/robo/types';
import { pct, usd, REASON_LABELS } from '../../lib/robo/format';
import { download } from '../../lib/presentation/export';

use([LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

const props = defineProps<{ index: RoboIndex; doc: ScoreDoc; owner: string }>();

const m = computed(() => props.doc.backtest.metrics);
const bench = computed(() => props.index.benchmarks['60/40']!);
const capital = computed(() => props.index.backtest.initial_capital);

const option = computed(() => ({
  animationDuration: 400,
  grid: { left: 44, right: 12, top: 36, bottom: 28 },
  legend: { top: 0, textStyle: { color: '#475569', fontSize: 12 } },
  tooltip: {
    trigger: 'axis',
    valueFormatter: (v: number) => (v * capital.value).toLocaleString('en-US', { maximumFractionDigits: 0 }),
  },
  xAxis: { type: 'time', axisLabel: { color: '#64748b' }, splitLine: { show: false } },
  yAxis: {
    type: 'value',
    scale: true,
    axisLabel: { color: '#64748b', formatter: (v: number) => v.toFixed(1) },
    splitLine: { lineStyle: { color: '#f1f5f9' } },
  },
  series: [
    { name: `${props.owner}組合`, type: 'line', showSymbol: false, lineStyle: { width: 2, color: '#0f766e' }, itemStyle: { color: '#0f766e' }, data: props.doc.backtest.equity },
    { name: '60/40（QQQ/IEF）', type: 'line', showSymbol: false, lineStyle: { width: 1.2, color: '#94a3b8', type: 'dashed' }, itemStyle: { color: '#94a3b8' }, data: bench.value.equity },
  ],
}));

const cards = computed(() => [
  { label: '總報酬', a: pct(m.value.total_return), b: pct(bench.value.metrics.total_return) },
  { label: '年化報酬', a: pct(m.value.cagr), b: pct(bench.value.metrics.cagr) },
  { label: '年化波動', a: pct(m.value.ann_vol), b: pct(bench.value.metrics.ann_vol) },
  { label: '最大回撤', a: pct(m.value.max_drawdown), b: pct(bench.value.metrics.max_drawdown) },
  { label: 'Sharpe', a: m.value.sharpe.toFixed(2), b: bench.value.metrics.sharpe.toFixed(2) },
]);

// ── trade log ──
const filter = ref<'all' | TradeReason>('all');
const showAll = ref(false);
const filtered = computed(() => {
  const t = props.doc.trades.filter((x) => filter.value === 'all' || x.reason === filter.value);
  return [...t].reverse();
});
const visible = computed(() => (showAll.value ? filtered.value : filtered.value.slice(0, 12)));
const counts = computed(() => {
  const c: Record<string, number> = {};
  for (const t of props.doc.trades) c[t.reason] = (c[t.reason] ?? 0) + 1;
  return c;
});

function downloadCsv() {
  const cols = ['signal_date', 'trade_date', 'ticker', 'side', 'shares', 'price', 'price_as_printed', 'shares_as_printed', 'notional', 'cost', 'weight_before', 'weight_target', 'weight_after', 'reason'] as const;
  const lines = [cols.join(','), ...props.doc.trades.map((t) => cols.map((c) => t[c]).join(','))];
  download(`trades_score_${props.doc.score}.csv`, lines.join('\r\n'), 'text/csv');
}
</script>

<template>
  <div class="mt-8 border-t border-slate-200 pt-6">
    <h3 class="font-semibold text-slate-900">如果從 2021 年開始照這套規則投資</h3>
    <p class="mt-1 text-sm leading-relaxed text-slate-500">
      Walk-forward 回測：每次決策只用當時已知的資料，{{ m.start }} 投入 {{ usd(capital) }}，到 {{ m.end }}。
      包含 2022 年股債同時下跌。虛線是 60% QQQ／40% IEF 的對照組，同樣每季再平衡。
    </p>

    <div class="mt-3 h-64 w-full">
      <VChart :option="option" autoresize :aria-label="`${owner}組合與 60/40 對照組的淨值走勢`" />
    </div>

    <div class="mt-3 overflow-x-auto">
      <table class="w-full min-w-[30rem] text-sm">
        <thead>
          <tr class="border-b border-slate-200 text-left text-xs text-slate-500">
            <th class="py-1.5 font-medium" />
            <th v-for="c in cards" :key="c.label" class="py-1.5 text-right font-medium">{{ c.label }}</th>
          </tr>
        </thead>
        <tbody>
          <tr class="border-b border-slate-100">
            <td class="py-1.5 font-medium text-teal-800">{{ owner }}組合</td>
            <td v-for="c in cards" :key="c.label" class="py-1.5 text-right font-medium tabular-nums">{{ c.a }}</td>
          </tr>
          <tr>
            <td class="py-1.5 text-slate-500">60/40</td>
            <td v-for="c in cards" :key="c.label" class="py-1.5 text-right text-slate-500 tabular-nums">{{ c.b }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="mt-2 text-xs text-slate-500">
      逐年報酬：
      <span v-for="(v, y) in doc.backtest.yearly" :key="y" class="mr-3 tabular-nums" :class="v < 0 ? 'text-rose-700' : ''">{{ y }} {{ pct(v) }}</span>
      （最後一年只算到 {{ m.end }}）。過去績效不代表未來。
    </p>

    <div class="mt-6 flex flex-wrap items-center gap-2">
      <p class="mr-auto font-medium text-slate-900">交易紀錄（{{ doc.trades.length }} 筆）</p>
      <select v-model="filter" class="rounded-md border border-slate-300 px-2 py-1 text-sm">
        <option value="all">全部</option>
        <option v-for="(label, k) in REASON_LABELS" :key="k" :value="k">{{ label }}（{{ counts[k] ?? 0 }}）</option>
      </select>
      <button type="button" class="rounded-md border border-slate-300 px-3 py-1 text-sm text-slate-600 hover:bg-slate-100" @click="downloadCsv">
        下載 CSV
      </button>
    </div>
    <div class="mt-2 overflow-x-auto">
      <table class="w-full min-w-[40rem] text-sm">
        <thead>
          <tr class="border-b border-slate-200 text-left text-xs text-slate-500">
            <th class="py-1.5 font-medium">成交日</th>
            <th class="py-1.5 font-medium">原因</th>
            <th class="py-1.5 font-medium">標的</th>
            <th class="py-1.5 font-medium">買賣</th>
            <th class="py-1.5 text-right font-medium">股數</th>
            <th class="py-1.5 text-right font-medium">成交價</th>
            <th class="py-1.5 text-right font-medium">金額</th>
            <th class="py-1.5 text-right font-medium">權重 前→後</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(t, i) in visible" :key="i" class="border-b border-slate-100">
            <td class="py-1.5 tabular-nums">{{ t.trade_date }}</td>
            <td class="py-1.5 text-slate-500">{{ REASON_LABELS[t.reason] }}</td>
            <td class="py-1.5">{{ t.ticker }}</td>
            <td class="py-1.5 font-medium" :class="t.side === 'BUY' ? 'text-teal-700' : 'text-rose-700'">{{ t.side === 'BUY' ? '買' : '賣' }}</td>
            <td class="py-1.5 text-right tabular-nums">{{ t.shares_as_printed.toLocaleString() }}</td>
            <td class="py-1.5 text-right tabular-nums">{{ t.price_as_printed.toFixed(2) }}</td>
            <td class="py-1.5 text-right tabular-nums">{{ usd(t.notional) }}</td>
            <td class="py-1.5 text-right text-slate-500 tabular-nums">{{ pct(t.weight_before) }} → {{ pct(t.weight_after) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <button
      v-if="filtered.length > 12"
      type="button"
      class="mt-2 text-sm text-slate-500 underline underline-offset-2 hover:text-slate-800"
      @click="showAll = !showAll"
    >
      {{ showAll ? '只看最近 12 筆' : `顯示全部 ${filtered.length} 筆` }}
    </button>
    <p class="mt-2 text-xs leading-relaxed text-slate-400">
      價格與股數為當日實際報價（XLE 於 2025-12-05 一股拆兩股，之前的交易以拆股前的價格顯示）。配息在除息日轉入現金，現金以 13 週美國國庫券利率計息。
    </p>
  </div>
</template>
