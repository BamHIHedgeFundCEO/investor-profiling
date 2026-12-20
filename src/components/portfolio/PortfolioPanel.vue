<script setup lang="ts">
// The asset-allocation layer: the questionnaire's score picks one of 101 pre-computed
// portfolios (backtest/export_web.py). Nothing is optimised in the browser.
import { computed, ref, watchEffect } from 'vue';
import type { ScoringLayer } from '../../lib/scoring/types';
import type { RoboIndex, ScoreDoc } from '../../lib/robo/types';
import { loadIndex, loadScore } from '../../lib/robo/load';
import { productScore } from '../../lib/robo/rebalance';
import { pct, usd, TICKER_COLORS, CASH } from '../../lib/robo/format';
import RebalancePanel from './RebalancePanel.vue';
import BacktestPanel from './BacktestPanel.vue';
import FrontierChart from './FrontierChart.vue';
import PortfolioFit from './PortfolioFit.vue';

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
const dropped = computed(() => rows.value.filter((r) => r.weight < 0.005 && r.ticker !== CASH));
const cashW = computed(() => doc.value?.current.weights[CASH] ?? 0);
</script>

<template>
  <section class="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
    <h2 class="text-lg font-semibold text-slate-900">{{ owner }}投資組合</h2>
    <p v-if="error" class="mt-3 rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700">
      投資組合資料載入失敗（{{ error }}）。請重新整理頁面。
    </p>
    <p v-else-if="!doc || !index" class="mt-3 text-sm text-slate-500">載入中…</p>

    <template v-else>
      <p class="mt-1 leading-relaxed text-slate-600">
        {{ who ?? '你' }}是<span class="font-semibold text-slate-900">{{ doc.investor_type }}</span>（{{ s.effective_risk.toFixed(1) }} 分），能接受每年大約 <span class="font-semibold text-slate-900">±{{ pct(doc.target_vol) }}</span> 的起伏。機器人在這個範圍內，挑出長期預期報酬最高的組合：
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
              <span v-if="r.ticker !== CASH" class="ml-1 text-xs text-slate-400">{{ r.ticker }}</span>
            </td>
            <td class="py-2 text-slate-500">{{ r.role }}</td>
            <td class="py-2 text-right tabular-nums">{{ pct(r.weight) }}</td>
            <td class="py-2 text-right tabular-nums">{{ usd(amount * r.weight) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="cashW >= 0.005" class="mt-3 rounded-lg bg-stone-50 px-4 py-3 text-sm leading-relaxed text-stone-700">
        為什麼有 {{ pct(cashW, 0) }} 放現金？{{ who ?? '你' }}能接受的起伏只有 ±{{ pct(doc.target_vol) }}。與其換成一個比較保守、但報酬也低很多的 ETF 組合，不如保留機器人認為「每單位風險報酬最好」的那一組 ETF，只是少放一點，其餘放在美國短期國庫券（目前年利率約 {{ pct(index.frontier.rf) }}，幾乎不會波動）。下面的圖會說明為什麼這樣比較好。
      </p>
      <p v-if="dropped.length" class="mt-2 text-xs text-slate-500">
        未納入（低於 0.5%）：{{ dropped.map((r) => `${r.name} ${r.ticker}`).join('、') }}。同樣的風險下，其他資產在模型估計中提供較好的報酬或分散效果。
      </p>

      <div class="mt-5 grid gap-3 sm:grid-cols-3">
        <div class="rounded-lg bg-slate-50 p-4">
          <p class="text-xs text-slate-500">預期每年報酬</p>
          <p class="mt-1 text-xl font-semibold text-slate-900 tabular-nums">{{ pct(doc.current.exp_return) }}</p>
        </div>
        <div class="rounded-lg bg-slate-50 p-4">
          <p class="text-xs text-slate-500">每年起伏大約</p>
          <p class="mt-1 text-xl font-semibold text-slate-900 tabular-nums">±{{ pct(doc.current.exp_vol) }}</p>
        </div>
        <div class="rounded-lg bg-slate-50 p-4">
          <p class="text-xs text-slate-500">3 年裡大概有 2 年落在</p>
          <p class="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
            {{ pct(doc.current.range_2_in_3[0]) }} ～ {{ pct(doc.current.range_2_in_3[1]) }}
          </p>
        </div>
      </div>
      <p v-if="doc.current.at_min_variance" class="mt-3 rounded-lg bg-amber-50 px-4 py-3 text-sm leading-relaxed text-amber-900">
        {{ who ?? '你' }}能接受的起伏（±{{ pct(doc.target_vol) }}）比這些資產最穩的組合（±{{ pct(doc.current.exp_vol) }}）還小，所以給的已經是最穩的組合。
      </p>
      <details class="mt-3 text-xs leading-relaxed text-slate-500">
        <summary class="cursor-pointer text-slate-500 hover:text-slate-700">這個配置怎麼算出來的？</summary>
        <p class="mt-2">
          用 {{ index.as_of }} 的收盤資料，以 Black–Litterman 模型（市場均衡報酬＋{{ doc.current.view_set }} 的長期預測）估計各資產的報酬，再在可接受的波動（σ* = {{ pct(doc.target_vol) }}）以內選出預期報酬最高的組合，只做多、不加槓桿。可以持有現金（賺 13 週美國國庫券利率），所以比例加總可以小於 100%，剩下的就是現金；風險低於「最佳風險組合」的人，ETF 部分都是同一組比例，只是放多放少不同（資本市場線、Tobin 分離定理）。分數 {{ s.effective_risk.toFixed(1) }} 四捨五入為 {{ score }} 分，使用預先算好的第 {{ score }} 號組合。預期值是模型估計，不是保證；「3 年有 2 年」以常態分布近似。
        </p>
      </details>

      <div class="mt-8 border-t border-slate-200 pt-6">
        <h3 class="text-lg font-semibold text-slate-900">{{ who ?? '你' }}在所有可能的組合裡站在哪？</h3>
        <p class="mt-1 leading-relaxed text-slate-600">
          往右代表起伏越大、往上代表預期報酬越高。每一個點都是一種配置方式，越往左上越划算。
        </p>
        <FrontierChart class="mt-3" :index="index" :doc="doc" :who="who ?? '你'" />
        <ul class="mt-2 space-y-1 text-sm leading-relaxed text-slate-600">
          <li><span class="font-medium text-slate-500">虛線</span>：只用 7 檔 ETF，在每一種起伏下能做到的最高報酬。</li>
          <li>
            <span class="font-medium text-teal-700">實線</span>：再加入現金之後。從「現金」連到
            <span class="font-medium text-teal-700">◇ 最佳風險組合</span>（起伏 ±{{ pct(index.frontier.tangency.vol) }}、預期 {{ pct(index.frontier.tangency.ret) }}）的直線，在◇左邊都比虛線高：同樣的起伏，報酬更高；過了◇，兩條線就重疊了（風險要更高，只能多放股票類 ETF）。垂直的點線是{{ who ?? '你' }}能接受的起伏。
          </li>
          <li>
            <span class="font-medium text-amber-600">★ {{ who ?? '你' }}</span>：起伏 ±{{ pct(doc.current.exp_vol) }}、預期 {{ pct(doc.current.exp_return) }}，<template v-if="doc.current.exp_vol < index.frontier.tangency.vol - 1e-4">落在這條直線上 ——「最佳風險組合」放 {{ pct(1 - cashW, 0) }}、現金放 {{ pct(cashW, 0) }}。</template>
            <template v-else>已經超過最佳風險組合的起伏，所以不放現金，改多放股票類 ETF 來換取更高的報酬。</template>
          </li>
        </ul>
        <p class="mt-2 text-xs text-slate-500">預期報酬是 {{ index.frontier.as_of }} 的模型估計（Black–Litterman），不是保證。</p>
      </div>

      <PortfolioFit :doc="doc" :s="s" :who="who ?? '你'" :owner="owner" />
      <RebalancePanel :index="index" :doc="doc" :s="s" :owner="owner" />
      <BacktestPanel :index="index" :doc="doc" :owner="owner" />
    </template>
  </section>
</template>
