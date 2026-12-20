<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import type { ScoringLayer } from '../../lib/scoring/types';
import type { RoboIndex, ScoreDoc } from '../../lib/robo/types';
import { driftReport, planRebalance, type Plan } from '../../lib/robo/rebalance';
import { pct, usd, TICKER_COLORS, CASH, tickerLabel } from '../../lib/robo/format';

const props = defineProps<{ index: RoboIndex; doc: ScoreDoc; s: ScoringLayer; owner: string }>();

const p = computed(() => props.index.policy);
const name = (t: string) => props.index.universe.find((a) => a.ticker === t)?.name ?? t;
const cashW = computed(() => props.doc.current.weights[CASH] ?? 0);
const lockedByGuardrail = computed(() => props.s.guardrails.includes('quarterly_rebalance_locked'));

// How the target itself moved over the last four quarterly reviews.
const recent = computed(() => props.doc.history.slice(-4));
const shown = computed(() =>
  props.index.universe.map((a) => a.ticker).filter((t) => recent.value.some((h) => (h.weights[t] ?? 0) >= 0.005)),
);
const datesOf = (reason: string) => [...new Set(props.doc.trades.filter((t) => t.reason === reason).map((t) => t.trade_date))];
const driftDates = computed(() => datesOf('drift_band'));
const quarterlyDates = computed(() => datesOf('quarterly_rebalance'));
const driftYears = computed(() => [...new Set(driftDates.value.map((d) => d.slice(0, 4)))].join('、'));

// A concrete example on the portfolio's own largest ETF: the band it may move in.
// Cash is not checked against the band (the engine does the same), so it is never the example.
const biggest = computed(() => {
  const [t, w] = Object.entries(props.doc.current.weights).filter(([k]) => k !== CASH).sort((a, b) => b[1] - a[1])[0]!;
  const band = p.value.drift_band;
  return { ticker: t, name: name(t), target: w, lo: Math.max(w - band, 0), hi: Math.min(w + band, 1) };
});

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
    <h3 class="text-lg font-semibold text-slate-900">什麼時候會調整？（再平衡）</h3>
    <p class="mt-1 leading-relaxed text-slate-600">
      股票漲多了、公債跌了，組合的比例就會慢慢跑掉。機器人只在兩種時候把它調回來：
    </p>

    <div class="mt-4 grid gap-3 sm:grid-cols-2">
      <div class="rounded-lg border border-slate-200 p-4">
        <p class="font-medium text-slate-900">① 每季檢查一次</p>
        <p class="mt-1 text-sm leading-relaxed text-slate-600">
          每年 3、6、9、12 月底檢查，順便用最新資料更新目標比例。下一次：<span class="font-medium text-slate-800">{{ index.next_review }}</span>
        </p>
      </div>
      <div class="rounded-lg border border-slate-200 p-4">
        <p class="font-medium text-slate-900">② 跑掉太多就提早調</p>
        <p class="mt-1 text-sm leading-relaxed text-slate-600">
          任何一檔 ETF 比目標多或少 {{ pct(p.drift_band, 0) }} 以上，不等季底，隔天就調回來。<template v-if="cashW > 0">現金不用檢查：它就是買完 ETF 剩下的部分。</template>
        </p>
      </div>
    </div>

    <!-- The band on the portfolio's own largest holding -->
    <div class="mt-4 rounded-lg bg-slate-50 p-4">
      <p class="text-sm text-slate-700">
        以{{ owner }}最大的持股 <span class="font-medium">{{ biggest.name }}（{{ biggest.ticker }}）</span>為例，目標 {{ pct(biggest.target, 0) }}：
      </p>
      <div class="relative mt-3 h-2.5 rounded-full bg-amber-200/70">
        <div
          class="absolute inset-y-0 rounded-full bg-teal-600/80"
          :style="{ left: `${biggest.lo * 100}%`, width: `${(biggest.hi - biggest.lo) * 100}%` }"
        />
        <div class="absolute -top-1 h-4.5 w-0.5 bg-slate-900" :style="{ left: `${biggest.target * 100}%` }" />
      </div>
      <div class="mt-1.5 flex justify-between text-[11px] text-slate-400 tabular-nums"><span>0%</span><span>100%</span></div>
      <p class="mt-1 text-sm leading-relaxed text-slate-600">
        比例在 <span class="font-medium text-teal-800">{{ pct(biggest.lo, 0) }}～{{ pct(biggest.hi, 0) }}</span> 之間就不動；跑出這個範圍（黃色區），就賣掉多的、買回少的。
      </p>
    </div>

    <p class="mt-4 text-sm leading-relaxed text-slate-600">
      2021 年到現在，{{ owner }}組合一共調整了 <span class="font-semibold text-slate-900">{{ quarterlyDates.length + driftDates.length }} 次</span>：季度檢查 {{ quarterlyDates.length }} 次<template v-if="driftDates.length">、提早調整 {{ driftDates.length }} 次（{{ driftYears }} 年）</template><template v-else>，從來沒有跑掉到需要提早調整</template>。<template v-if="lockedByGuardrail">{{ owner }}護欄要求「固定每季再平衡」：除了這兩種情況，不會因為新聞臨時改動。</template>
    </p>

    <details class="group mt-4 rounded-lg border border-slate-200">
      <summary class="cursor-pointer px-4 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50">最近四次檢查的目標比例</summary>
      <div class="overflow-x-auto px-4 pb-3">
        <table class="w-full min-w-[28rem] text-sm">
          <thead>
            <tr class="border-b border-slate-200 text-left text-xs text-slate-500">
              <th class="py-1.5 font-medium">檢查日</th>
              <th v-for="t in shown" :key="t" class="py-1.5 text-right font-medium">{{ tickerLabel(t) }}</th>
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
        <p class="mt-2 text-xs text-slate-500">
          細節：差距小於 {{ pct(p.min_trade_weight) }} 的不交易（避免為零頭付手續費）；只買賣整股；每筆交易扣 {{ pct(p.cost_bps / 1e4, 2) }} 手續費與滑價。
        </p>
      </div>
    </details>

    <!-- calculator -->
    <details class="mt-3 rounded-lg border border-slate-200">
      <summary class="cursor-pointer px-4 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50">自己試算：我現在的持股要不要調？</summary>
      <div class="px-4 pb-4">
      <p class="text-sm text-slate-500">輸入目前每一檔的市值（美元），就會告訴你要不要調、要買賣幾股。價格用 {{ index.as_of }} 收盤價。</p>
      <div class="mt-3 flex flex-wrap gap-2">
        <button type="button" class="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100" @click="fillDrifted">
          填入範例：投入 10 萬美元後，股票漲 25%、公債跌 5%
        </button>
        <button type="button" class="rounded-md px-3 py-1.5 text-xs text-slate-500 hover:bg-slate-200/60" @click="clearAll">清空</button>
      </div>
      <div class="mt-3 grid gap-2 sm:grid-cols-2">
        <label v-for="a in index.universe" :key="a.ticker" class="flex items-center justify-between gap-2 text-sm">
          <span class="text-slate-600">
            <span class="mr-1.5 inline-block size-2 rounded-full" :style="{ background: TICKER_COLORS[a.ticker] }" />{{ a.ticker === CASH ? '帳上現金' : a.name }}
            <span v-if="a.ticker !== CASH" class="text-xs text-slate-400">{{ a.ticker }}</span>
          </span>
          <input v-model.number="values[a.ticker]" type="number" min="0" step="100" class="w-28 rounded-md border border-slate-300 bg-white px-2 py-1 text-right tabular-nums" />
        </label>
        <label class="flex items-center justify-between gap-2 text-sm">
          <span class="text-slate-600">要再投入的現金</span>
          <input v-model.number="newCash" type="number" min="0" step="100" class="w-28 rounded-md border border-slate-300 bg-white px-2 py-1 text-right tabular-nums" />
        </label>
      </div>

      <div v-if="report.total > 0" class="mt-4 text-sm">
        <p :class="report.triggered ? 'font-medium text-amber-800' : 'text-slate-600'">
          {{ report.triggered ? `要調整：有資產跑掉 ${pct(report.maxDrift)}，超過 ${pct(p.drift_band, 0)}。` : `先不用調：最多只跑掉 ${pct(report.maxDrift)}，還沒到 ${pct(p.drift_band, 0)}，等 ${index.next_review} 季度檢查即可。` }}
        </p>
        <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
          <span v-for="r in report.rows.filter((x) => x.value > 0 || x.target >= 0.005)" :key="r.ticker" class="tabular-nums">
            {{ tickerLabel(r.ticker) }} 目前 {{ pct(r.weight) }}／目標 {{ pct(r.target) }}
          </span>
        </div>
      </div>

      <button
        type="button"
        class="mt-4 rounded-md bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-40"
        :disabled="report.total + newCash <= 0"
        @click="compute"
      >
        列出要買賣什麼
      </button>

      <div v-if="plan" class="mt-4">
        <p v-if="!plan.trades.length" class="text-sm text-slate-600">每一檔都已接近目標，不需要交易。</p>
        <p v-else-if="!report.triggered && newCash <= 0" class="mb-2 text-xs text-slate-500">
          還沒到門檻，機器人會等季度檢查才調。下面是「如果現在就調」的清單，僅供參考。
        </p>
        <table v-if="plan.trades.length" class="w-full text-sm">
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
          預估手續費 {{ usd(plan.totalCost, 2) }}，調整後帳上現金 {{ usd(plan.cashLeft, 2) }}。調整後：{{ plan.after.filter((a) => a.target >= 0.005 || a.value > 0).map((a) => `${tickerLabel(a.ticker)} ${pct(a.weight)}`).join('、') }}。
        </p>
      </div>
      </div>
    </details>
  </div>
</template>
