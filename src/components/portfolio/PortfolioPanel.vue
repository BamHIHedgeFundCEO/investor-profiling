<script setup lang="ts">
// The asset-allocation layer: the questionnaire's score picks one of 101 pre-computed
// portfolios (backtest/export_web.py). Nothing is optimised in the browser.
import { computed, ref, watchEffect } from 'vue';
import type { ScoringLayer } from '../../lib/scoring/types';
import type { RoboIndex, ScoreDoc } from '../../lib/robo/types';
import { loadIndex, loadScore } from '../../lib/robo/load';
import { productScore } from '../../lib/robo/rebalance';
import { pct, usd, TICKER_COLORS } from '../../lib/robo/format';
import RebalancePanel from './RebalancePanel.vue';
import BacktestPanel from './BacktestPanel.vue';

const props = defineProps<{ s: ScoringLayer; who?: string }>();

const index = ref<RoboIndex | null>(null);
const doc = ref<ScoreDoc | null>(null);
const error = ref<string | null>(null);
const amount = ref(100_000);

const score = computed(() => productScore(props.s.effective_risk));
watchEffect(async () => {
  error.value = null;
  try {
    const [i, d] = await Promise.all([loadIndex(), loadScore(score.value)]);
    index.value = i;
    doc.value = d;
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e);
  }
});

const owner = computed(() => (props.who ? `${props.who}的` : '你的'));
const rows = computed(() => {
  if (!doc.value || !index.value) return [];
  return index.value.universe
    .map((a) => ({ ...a, weight: doc.value!.current.weights[a.ticker] ?? 0 }))
    .sort((a, b) => b.weight - a.weight);
});
const held = computed(() => rows.value.filter((r) => r.weight >= 0.005));
const dropped = computed(() => rows.value.filter((r) => r.weight < 0.005));
</script>

<template>
  <section class="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
    <h2 class="text-lg font-semibold text-slate-900">{{ owner }}投資組合</h2>
    <p v-if="error" class="mt-3 rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700">
      投資組合資料載入失敗（{{ error }}）。請重新整理頁面。
    </p>
    <p v-else-if="!doc || !index" class="mt-3 text-sm text-slate-500">載入中…</p>

    <template v-else>
      <p class="mt-1 text-sm leading-relaxed text-slate-500">
        風險分數 {{ s.effective_risk.toFixed(1) }} 分，對應以 {{ score }} 分預先計算的組合（{{ doc.investor_type }}）。
        依 {{ index.as_of }} 收盤資料，以 Black–Litterman 模型估計報酬，在可承受的波動以內選出預期報酬最高的配置。
      </p>

      <!-- stacked bar -->
      <div class="mt-5 flex h-4 w-full overflow-hidden rounded-full bg-slate-100" role="img" :aria-label="held.map((r) => `${r.name} ${pct(r.weight)}`).join('，')">
        <div v-for="r in held" :key="r.ticker" :style="{ width: `${r.weight * 100}%`, background: TICKER_COLORS[r.ticker] }" />
      </div>

      <div class="mt-4 flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <label for="amount">以投入金額</label>
        <input
          id="amount"
          v-model.number="amount"
          type="number"
          min="0"
          step="1000"
          class="w-32 rounded-md border border-slate-300 px-2 py-1 text-right tabular-nums"
        />
        <span>美元為例：</span>
      </div>

      <table class="mt-3 w-full text-sm">
        <thead>
          <tr class="border-b border-slate-200 text-left text-xs text-slate-500">
            <th class="py-2 font-medium">資產</th>
            <th class="py-2 font-medium">在組合裡的角色</th>
            <th class="py-2 text-right font-medium">比例</th>
            <th class="py-2 text-right font-medium">金額</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in held" :key="r.ticker" class="border-b border-slate-100">
            <td class="py-2">
              <span class="mr-2 inline-block size-2.5 rounded-full" :style="{ background: TICKER_COLORS[r.ticker] }" />
              <span class="font-medium text-slate-800">{{ r.name }}</span>
              <span class="ml-1 text-xs text-slate-400">{{ r.ticker }}</span>
            </td>
            <td class="py-2 text-slate-500">{{ r.role }}</td>
            <td class="py-2 text-right tabular-nums">{{ pct(r.weight) }}</td>
            <td class="py-2 text-right tabular-nums">{{ usd(amount * r.weight) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="dropped.length" class="mt-2 text-xs text-slate-500">
        未納入（低於 0.5%）：{{ dropped.map((r) => `${r.name} ${r.ticker}`).join('、') }}。同樣的風險下，其他資產在模型估計中提供較好的報酬或分散效果。
      </p>

      <div class="mt-5 grid gap-3 sm:grid-cols-3">
        <div class="rounded-lg bg-slate-50 p-4">
          <p class="text-xs text-slate-500">預期年報酬</p>
          <p class="mt-1 text-xl font-semibold text-slate-900 tabular-nums">{{ pct(doc.current.exp_return) }}</p>
        </div>
        <div class="rounded-lg bg-slate-50 p-4">
          <p class="text-xs text-slate-500">預期年波動</p>
          <p class="mt-1 text-xl font-semibold text-slate-900 tabular-nums">{{ pct(doc.current.exp_vol) }}</p>
        </div>
        <div class="rounded-lg bg-slate-50 p-4">
          <p class="text-xs text-slate-500">大約每 3 年有 2 年落在</p>
          <p class="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
            {{ pct(doc.current.range_2_in_3[0]) }} ～ {{ pct(doc.current.range_2_in_3[1]) }}
          </p>
        </div>
      </div>
      <p v-if="doc.current.at_min_variance" class="mt-3 rounded-lg bg-amber-50 px-4 py-3 text-sm leading-relaxed text-amber-900">
        可接受的波動（{{ pct(doc.target_vol) }}）比這 7 檔資產最低能做到的 {{ pct(doc.current.exp_vol) }} 還低，
        所以給的是風險最低的組合。這組資產裡沒有短天期公債或貨幣市場基金，波動無法再往下壓。
      </p>
      <p class="mt-3 text-xs leading-relaxed text-slate-400">
        預期值為模型估計，不是保證；區間以常態分布近似。觀點來源：{{ doc.current.view_set }}。
      </p>

      <RebalancePanel :index="index" :doc="doc" :s="s" :owner="owner" />
      <BacktestPanel :index="index" :doc="doc" :owner="owner" />
    </template>
  </section>
</template>
