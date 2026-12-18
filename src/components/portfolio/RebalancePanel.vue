<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import type { ScoringLayer } from '../../lib/scoring/types';
import type { RoboIndex, ScoreDoc } from '../../lib/robo/types';
import { driftReport, planRebalance, type Plan } from '../../lib/robo/rebalance';
import { pct, signedPct, usd, TICKER_COLORS } from '../../lib/robo/format';

const props = defineProps<{ index: RoboIndex; doc: ScoreDoc; s: ScoringLayer; owner: string }>();

const p = computed(() => props.index.policy);
const name = (t: string) => props.index.universe.find((a) => a.ticker === t)?.name ?? t;
const lockedByGuardrail = computed(() => props.s.guardrails.includes('quarterly_rebalance_locked'));

// How the target itself moved over the last four quarterly reviews.
const recent = computed(() => props.doc.history.slice(-4));
const shown = computed(() =>
  props.index.universe.map((a) => a.ticker).filter((t) => recent.value.some((h) => (h.weights[t] ?? 0) >= 0.005)),
);
const driftDates = computed(() => [...new Set(props.doc.trades.filter((t) => t.reason === 'drift_band').map((t) => t.trade_date))]);
const driftYears = computed(() => [...new Set(driftDates.value.map((d) => d.slice(0, 4)))].join('、'));

// ── calculator ──
const values = reactive<Record<string, number>>(Object.fromEntries(props.index.universe.map((a) => [a.ticker, 0])));
const newCash = ref(0);
const plan = ref<Plan | null>(null);

function fillDrifted() {
  // Bought at target a while ago; equities then rallied 25% and bonds fell 5%.
  const move: Record<string, number> = { QQQ: 1.25, EWT: 1.25, UFO: 1.25, NLR: 1.25, XLE: 1.1, IEF: 0.95, GLD: 1.0 };
  for (const a of props.index.universe) {
    values[a.ticker] = Math.round(100_000 * (props.doc.current.weights[a.ticker] ?? 0) * (move[a.ticker] ?? 1));
  }
  newCash.value = 0;
  plan.value = null;
}
function clearAll() {
  for (const k of Object.keys(values)) values[k] = 0;
  newCash.value = 0;
  plan.value = null;
}

const report = computed(() => driftReport(values, props.doc.current.weights, p.value.drift_band));
function compute() {
  plan.value = planRebalance(values, newCash.value, props.doc.current.weights, props.index.universe, {
    minTradeWeight: p.value.min_trade_weight,
    costBps: p.value.cost_bps,
  });
}
</script>

<template>
  <div class="mt-8 border-t border-slate-200 pt-6">
    <h3 class="font-semibold text-slate-900">再平衡機制</h3>
    <p class="mt-1 text-sm leading-relaxed text-slate-500">
      市場漲跌會讓各資產的比例慢慢偏離目標。系統用兩種方式把{{ owner }}組合拉回來，回測用的也是完全相同的規則。
    </p>

    <div class="mt-4 grid gap-3 sm:grid-cols-2">
      <div class="rounded-lg border border-slate-200 p-4">
        <p class="font-medium text-slate-900">① 每季定期檢視</p>
        <p class="mt-1 text-sm leading-relaxed text-slate-600">
          每季最後一個交易日，用當時看得到的資料重新估計，更新目標比例，隔天收盤下單。下一次檢視：<span class="font-medium text-slate-800">{{ index.next_review }}</span>。
        </p>
      </div>
      <div class="rounded-lg border border-slate-200 p-4">
        <p class="font-medium text-slate-900">② 偏離門檻觸發</p>
        <p class="mt-1 text-sm leading-relaxed text-slate-600">
          兩次檢視之間，只要任一資產偏離目標達 {{ pct(p.drift_band, 0) }}（例如目標 30%、實際變成 35%），隔天就調回目標，不等到季底。
        </p>
      </div>
    </div>
    <ul class="mt-3 space-y-1 text-xs leading-relaxed text-slate-500">
      <li>· 差距小於 {{ pct(p.min_trade_weight) }} 的資產不交易，避免為了零頭付手續費。</li>
      <li>· 只買賣整股；每筆交易計入 {{ p.cost_bps }} bps（{{ pct(p.cost_bps / 1e4, 2) }}）的手續費與滑價。</li>
      <li v-if="driftDates.length">
        · 在回測期間，這個組合的偏離門檻觸發了 {{ driftDates.length }} 次（{{ driftYears }} 年）。每次都是賣出比例超標的資產、補足比例不足的資產。
      </li>
      <li v-else>· 在回測期間，這個組合的偏離從未達到門檻，所有調整都在季度檢視時完成。</li>
      <li v-if="lockedByGuardrail">· {{ owner }}護欄包含「固定每季再平衡」：除了上面兩種情況，不會因為市場消息臨時調整。</li>
    </ul>

    <p class="mt-5 text-sm font-medium text-slate-700">最近四次季度檢視的目標比例</p>
    <div class="mt-2 overflow-x-auto">
      <table class="w-full min-w-[28rem] text-sm">
        <thead>
          <tr class="border-b border-slate-200 text-left text-xs text-slate-500">
            <th class="py-1.5 font-medium">檢視日</th>
            <th v-for="t in shown" :key="t" class="py-1.5 text-right font-medium">{{ t }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="h in recent" :key="h.signal_date" class="border-b border-slate-100">
            <td class="py-1.5 text-slate-600 tabular-nums">{{ h.signal_date }}</td>
            <td v-for="t in shown" :key="t" class="py-1.5 text-right tabular-nums">{{ pct(h.weights[t] ?? 0) }}</td>
          </tr>
          <tr class="bg-teal-50/60">
            <td class="py-1.5 font-medium text-teal-800 tabular-nums">{{ doc.current.as_of }}（目前）</td>
            <td v-for="t in shown" :key="t" class="py-1.5 text-right font-medium text-teal-800 tabular-nums">
              {{ pct(doc.current.weights[t] ?? 0) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- calculator -->
    <div class="mt-6 rounded-lg bg-slate-50 p-4 sm:p-5">
      <p class="font-medium text-slate-900">再平衡試算</p>
      <p class="mt-1 text-sm text-slate-500">輸入目前各資產的市值（美元），系統會檢查是否觸發門檻，並列出要買賣的股數。價格採 {{ index.as_of }} 收盤。</p>
      <div class="mt-3 flex flex-wrap gap-2">
        <button type="button" class="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100" @click="fillDrifted">
          填入範例：照目標投入 10 萬美元後，股票漲 25%、公債跌 5%
        </button>
        <button type="button" class="rounded-md px-3 py-1.5 text-xs text-slate-500 hover:bg-slate-200/60" @click="clearAll">清空</button>
      </div>
      <div class="mt-3 grid gap-2 sm:grid-cols-2">
        <label v-for="a in index.universe" :key="a.ticker" class="flex items-center justify-between gap-2 text-sm">
          <span class="text-slate-600">
            <span class="mr-1.5 inline-block size-2 rounded-full" :style="{ background: TICKER_COLORS[a.ticker] }" />{{ a.name }}
            <span class="text-xs text-slate-400">{{ a.ticker }}</span>
          </span>
          <input v-model.number="values[a.ticker]" type="number" min="0" step="100" class="w-28 rounded-md border border-slate-300 bg-white px-2 py-1 text-right tabular-nums" />
        </label>
        <label class="flex items-center justify-between gap-2 text-sm">
          <span class="text-slate-600">要再投入的現金</span>
          <input v-model.number="newCash" type="number" min="0" step="100" class="w-28 rounded-md border border-slate-300 bg-white px-2 py-1 text-right tabular-nums" />
        </label>
      </div>

      <div v-if="report.total > 0" class="mt-4 text-sm">
        <p :class="report.triggered ? 'text-amber-800' : 'text-slate-600'">
          最大偏離 {{ pct(report.maxDrift) }}：{{ report.triggered ? `已達 ${pct(p.drift_band, 0)} 門檻，應該再平衡。` : `未達 ${pct(p.drift_band, 0)} 門檻，可以等到 ${index.next_review} 季度檢視。` }}
        </p>
        <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
          <span v-for="r in report.rows.filter((x) => x.value > 0 || x.target >= 0.005)" :key="r.ticker" class="tabular-nums">
            {{ r.ticker }} {{ pct(r.weight) }} / 目標 {{ pct(r.target) }}（{{ signedPct(r.drift) }}）
          </span>
        </div>
      </div>

      <button
        type="button"
        class="mt-4 rounded-md bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-40"
        :disabled="report.total + newCash <= 0"
        @click="compute"
      >
        算出調回目標的交易清單
      </button>

      <div v-if="plan" class="mt-4">
        <p v-if="!plan.trades.length" class="text-sm text-slate-600">每項資產都已接近目標，不需要交易。</p>
        <p v-else-if="!report.triggered && newCash <= 0" class="mb-2 text-xs text-slate-500">
          還沒達到門檻，系統會等到季度檢視才調整。下面是「如果現在就調回目標」的清單，僅供參考。
        </p>
        <table v-else class="w-full text-sm">
          <thead>
            <tr class="border-b border-slate-200 text-left text-xs text-slate-500">
              <th class="py-1.5 font-medium">動作</th>
              <th class="py-1.5 font-medium">資產</th>
              <th class="py-1.5 text-right font-medium">股數</th>
              <th class="py-1.5 text-right font-medium">價格</th>
              <th class="py-1.5 text-right font-medium">金額</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in plan.trades" :key="t.ticker" class="border-b border-slate-100">
              <td class="py-1.5 font-medium" :class="t.side === 'BUY' ? 'text-teal-700' : 'text-rose-700'">{{ t.side === 'BUY' ? '買進' : '賣出' }}</td>
              <td class="py-1.5">{{ name(t.ticker) }} <span class="text-xs text-slate-400">{{ t.ticker }}</span></td>
              <td class="py-1.5 text-right tabular-nums">{{ t.shares.toLocaleString() }}</td>
              <td class="py-1.5 text-right tabular-nums">{{ usd(t.price, 2) }}</td>
              <td class="py-1.5 text-right tabular-nums">{{ usd(t.amount) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="plan.trades.length" class="mt-2 text-xs text-slate-500">
          預估手續費 {{ usd(plan.totalCost, 2) }}，交易後剩餘現金 {{ usd(plan.cashLeft, 2) }}。調整後：
          {{ plan.after.filter((a) => a.target >= 0.005 || a.value > 0).map((a) => `${a.ticker} ${pct(a.weight)}`).join('、') }}。
        </p>
      </div>
    </div>
  </div>
</template>
