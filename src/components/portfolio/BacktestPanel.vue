<script setup lang="ts">
import { computed, ref } from 'vue';
import { use } from 'echarts/core';
import { LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import VChart from 'vue-echarts';
import 'vue-echarts/style.css';
import type { RoboIndex, ScoreDoc, TradeReason } from '../../lib/robo/types';
import { pct, signedPct, usd, REASON_LABELS, CASH } from '../../lib/robo/format';
import { download } from '../../lib/presentation/export';

use([LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

const props = defineProps<{ index: RoboIndex; doc: ScoreDoc; owner: string }>();

const m = computed(() => props.doc.backtest.metrics);
// Average cash share over the quarterly targets: whether the 2022 caveat applies at all.
const avgCash = computed(() => {
  const h = props.doc.history;
  return h.length ? h.reduce((s, x) => s + (x.weights[CASH] ?? 0), 0) / h.length : 0;
});
const capital = computed(() => props.index.backtest.initial_capital);

// Compared with the plain stock/bond mix that is the usual answer for this investor
// type (config.yaml: type_benchmark), not one 60/40 for everyone.
const benchKey = computed(() => props.index.type_benchmark?.[props.doc.investor_type] ?? '60/40');
const bench = computed(() => props.index.benchmarks[benchKey.value]!);
const split = computed(() => {
  const w = bench.value.weights;
  return { stock: Math.round((w.QQQ ?? 0) * 100), bond: Math.round((w.IEF ?? 0) * 100) };
});
const benchLabel = computed(() =>
  split.value.bond ? `${split.value.stock}% 股票＋${split.value.bond}% 公債` : '100% 股票',
);

const option = computed(() => ({
  animationDuration: 400,
  grid: { left: 64, right: 12, top: 36, bottom: 28 },
  legend: { top: 0, textStyle: { color: '#475569', fontSize: 12 } },
  tooltip: {
    trigger: 'axis',
    valueFormatter: (v: number) => usd(v * capital.value),
  },
  xAxis: { type: 'time', axisLabel: { color: '#64748b' }, splitLine: { show: false } },
  yAxis: {
    type: 'value',
    scale: true,
    axisLabel: { color: '#64748b', formatter: (v: number) => `${Math.round((v * capital.value) / 1e4)} 萬` },
    splitLine: { lineStyle: { color: '#f1f5f9' } },
  },
  series: [
    { name: `${props.owner}組合`, type: 'line', showSymbol: false, lineStyle: { width: 2.2, color: '#0f766e' }, itemStyle: { color: '#0f766e' }, data: props.doc.backtest.equity },
    { name: `對照：${benchLabel.value}`, type: 'line', showSymbol: false, lineStyle: { width: 1.4, color: '#94a3b8', type: 'dashed' }, itemStyle: { color: '#94a3b8' }, data: bench.value.equity },
  ],
}));

const pp = (x: number) => `${Math.abs(x * 100).toFixed(1)} 個百分點`;
// One plain sentence: did it earn more, and did it fall less?
const verdict = computed(() => {
  // Differences of the rounded figures, so the sentence matches the table below.
  const r = (x: number) => Math.round(x * 1000) / 1000;
  const dRet = r(m.value.cagr) - r(bench.value.metrics.cagr);
  const dDd = r(m.value.max_drawdown) - r(bench.value.metrics.max_drawdown); // > 0: fell less
  const ret = Math.abs(dRet) < 0.0005 ? '每年報酬差不多' : dRet > 0 ? `每年多賺 ${pp(dRet)}` : `每年少賺 ${pp(dRet)}`;
  const dd = Math.abs(dDd) < 0.0005 ? '最慘時跌得差不多' : dDd > 0 ? `最慘時少跌 ${pp(dDd)}` : `最慘時多跌 ${pp(dDd)}`;
  return `${ret}，${dd}。`;
});

const rows = computed(() => [
  { label: '平均每年報酬', hint: '年化報酬率', a: pct(m.value.cagr), b: pct(bench.value.metrics.cagr) },
  { label: '最慘時從高點跌了', hint: '最大回撤', a: pct(m.value.max_drawdown), b: pct(bench.value.metrics.max_drawdown) },
  { label: '最差的一年', hint: '', a: pct(m.value.worst_year), b: pct(bench.value.metrics.worst_year) },
  { label: '每年起伏大約', hint: '年化波動', a: `±${pct(m.value.ann_vol)}`, b: `±${pct(bench.value.metrics.ann_vol)}` },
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
    <h3 class="text-lg font-semibold text-slate-900">如果 2021 年初照這套方法投資 {{ usd(capital) }}</h3>
    <p class="mt-1 leading-relaxed text-slate-600">
      用過去的真實價格模擬一次（回測）。到 {{ m.end }}，結果會是：
    </p>

    <div class="mt-4 grid gap-3 sm:grid-cols-2">
      <div class="rounded-xl border-2 border-teal-600/70 bg-teal-50/40 p-4">
        <p class="text-sm font-medium text-teal-800">{{ owner }}組合</p>
        <p class="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">{{ usd(m.final_value) }}</p>
        <p class="text-sm text-slate-500 tabular-nums">{{ signedPct(m.total_return) }}</p>
      </div>
      <div class="rounded-xl border border-slate-200 p-4">
        <p class="text-sm font-medium text-slate-500">對照：{{ benchLabel }}</p>
        <p class="mt-1 text-2xl font-semibold text-slate-500 tabular-nums">{{ usd(bench.metrics.final_value) }}</p>
        <p class="text-sm text-slate-400 tabular-nums">{{ signedPct(bench.metrics.total_return) }}</p>
      </div>
    </div>
    <p class="mt-3 font-medium text-slate-800">跟對照組比：{{ verdict }}</p>

    <div class="mt-4 h-64 w-full">
      <VChart :option="option" autoresize :aria-label="`${owner}組合與對照組的資產走勢`" />
    </div>

    <div class="mt-3 overflow-x-auto">
      <table class="w-full min-w-[22rem] text-sm">
        <thead>
          <tr class="border-b border-slate-200 text-left text-xs text-slate-500">
            <th class="py-1.5 font-medium" />
            <th class="py-1.5 text-right font-medium text-teal-800">{{ owner }}組合</th>
            <th class="py-1.5 text-right font-medium">對照組</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.label" class="border-b border-slate-100">
            <td class="py-1.5 text-slate-700">{{ r.label }} <span v-if="r.hint" class="text-xs text-slate-400">{{ r.hint }}</span></td>
            <td class="py-1.5 text-right font-medium tabular-nums">{{ r.a }}</td>
            <td class="py-1.5 text-right text-slate-500 tabular-nums">{{ r.b }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="mt-4 rounded-lg bg-slate-50 p-4 text-sm leading-relaxed text-slate-600">
      <p class="font-medium text-slate-800">為什麼跟「{{ benchLabel }}」比？</p>
      <p class="mt-1">
        對{{ doc.investor_type }}的人，最簡單、最常見的做法就是買一檔股票 ETF 加一檔公債 ETF，比例固定在 {{ benchLabel }}。機器人要比這個簡單做法更好，才有用它的理由。這裡用 QQQ 代表股票、IEF 代表公債，同樣每季調回比例、同樣扣手續費。
      </p>
    </div>

    <details class="mt-3 rounded-lg border border-slate-200">
      <summary class="cursor-pointer px-4 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50">這個回測可信嗎？</summary>
      <ul class="space-y-1.5 px-4 pb-4 text-sm leading-relaxed text-slate-600">
        <li>· <span class="font-medium text-slate-800">不偷看未來</span>：每一季只用當時已經知道的價格和預測做決定，隔天才下單。</li>
        <li>· <span class="font-medium text-slate-800">算進真實成本</span>：每筆交易扣 {{ pct(index.policy.cost_bps / 1e4, 2) }}，只買整股，配息入帳、現金照國庫券利率計息。</li>
        <li>· <span class="font-medium text-slate-800">包含壞年份</span>：2022 年股票和公債同時大跌也在期間內。</li>
        <li v-if="avgCash >= 0.05">
          · <span class="font-medium text-amber-800">要打折的地方</span>：{{ owner }}組合平均有 {{ pct(avgCash, 0) }} 放現金。2022 年快速升息，公債大跌、現金反而賺利息，這是贏過對照組的主要原因之一；在降息、公債上漲的時期，同樣的配置可能會輸。
        </li>
        <li>
          · <span class="font-medium text-slate-800">可以重現</span>：同樣的資料和設定，每次跑出完全一樣的數字。用的資料和設定都有「指紋」（SHA-256），任何人重跑時可以先核對是不是同一份：
          <div class="mt-2 overflow-x-auto rounded-md bg-slate-900 px-3 py-2.5 font-mono text-[11px] leading-relaxed whitespace-nowrap text-slate-200">
            <div class="text-slate-400"># 資料與設定的 SHA-256（前 12 碼）</div>
            <div class="grid w-max grid-cols-[auto_auto] gap-x-6">
              <span>config.yaml</span><span>{{ index.provenance.config_sha256.slice(0, 12) }}</span>
              <template v-for="(h, f) in index.provenance.data_sha256" :key="f"><span>data/{{ f }}</span><span>{{ h.slice(0, 12) }}</span></template>
            </div>
            <div class="mt-2 text-slate-400"># 重跑（約 2 分鐘）</div>
            <div>cd backtest &amp;&amp; pip install -r requirements.txt</div>
            <div>python run_backtest.py&nbsp;&nbsp;# 回測 → outputs/</div>
            <div>python export_web.py&nbsp;&nbsp;&nbsp;# 這個網站用的 101 組配置</div>
            <div>python -m pytest -q&nbsp;&nbsp;&nbsp;&nbsp;# 含「重跑結果與 outputs/ 逐位元相同」</div>
          </div>
          <span class="mt-1 block text-xs text-slate-500">
            程式與資料：<a class="text-teal-700 underline" href="https://github.com/BamHIHedgeFundCEO/investor-profiling/tree/main/backtest" target="_blank" rel="noopener">GitHub · backtest/</a>
          </span>
        </li>
        <li class="pt-1 text-xs text-slate-500">
          逐年報酬：<span v-for="(v, y) in doc.backtest.yearly" :key="y" class="mr-2.5 tabular-nums" :class="v < 0 ? 'text-rose-700' : ''">{{ y }} {{ pct(v) }}</span>
          （{{ m.end.slice(0, 4) }} 只算到 {{ m.end.slice(5) }}）。過去績效不代表未來。
        </li>
      </ul>
    </details>

    <details class="mt-3 rounded-lg border border-slate-200">
      <summary class="cursor-pointer px-4 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50">交易紀錄（{{ doc.trades.length }} 筆）</summary>
      <div class="px-4 pb-4">
    <div class="flex flex-wrap items-center gap-2">
      <select v-model="filter" class="mr-auto rounded-md border border-slate-300 px-2 py-1 text-sm">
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
            <th class="py-1.5 text-right font-medium">比例 前→後</th>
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
      價格與股數為當日實際報價（XLE 於 2025-12-05 一股拆兩股，之前的交易以拆股前的價格顯示）。
    </p>
      </div>
    </details>
  </div>
</template>
