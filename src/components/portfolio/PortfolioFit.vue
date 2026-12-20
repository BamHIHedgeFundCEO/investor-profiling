<script setup lang="ts">
// Holds the portfolio up against what the respondent said: the loss they told us they
// could sit through (Q15), what they would do after a 20% fall (Q08), and the
// guardrails their answers triggered. Nothing here changes the portfolio: it only puts
// the questionnaire and the plan side by side, in dollars.
import { computed } from 'vue';
import type { ChoiceResponse, GuardrailId, ScoringLayer } from '../../lib/scoring/types';
import type { ScoreDoc } from '../../lib/robo/types';
import { guardrails as guardrailConfig } from '../../lib/scoring/data';
import { useSurveyStore } from '../../stores/survey';
import { pct, usd, CASH } from '../../lib/robo/format';

const props = defineProps<{ doc: ScoreDoc; s: ScoringLayer; who: string; owner: string }>();
const survey = useSurveyStore();
const AMOUNT = 100_000;

const picked = (id: string): number | null => {
  const r = survey.responses[id] as ChoiceResponse | undefined;
  return r && 'selected_index' in r ? r.selected_index : null;
};

const m = computed(() => props.doc.backtest.metrics);
// A bad year that comes round about once in 20: normal approximation, one-sided 5%.
const badYear = computed(() => props.doc.current.exp_return - 1.645 * props.doc.current.exp_vol);
const worstLoss = computed(() => Math.max(-m.value.max_drawdown, -badYear.value, 0));
// When (and whether) the portfolio got back above the peak it fell from: read off the curve.
const recovered = computed(() => {
  const eq = props.doc.backtest.equity;
  const trough = m.value.max_dd_trough;
  const peak = Math.max(...eq.filter(([d]) => d <= trough).map(([, v]) => v));
  return eq.find(([d, v]) => d > trough && v >= peak)?.[0] ?? null;
});

// Q15: −5 / −15 / −25 / −40 / −50% or more.
const Q15_LIMITS = [0.05, 0.15, 0.25, 0.4, 0.5];
const limit = computed(() => {
  const i = picked('Q15');
  return i === null ? null : Q15_LIMITS[i] ?? null;
});
const withinLimit = computed(() => limit.value !== null && worstLoss.value <= limit.value + 1e-9);

// Q08: sell everything / sell some / hold / buy more, after 50 → 40 萬.
const reaction = computed(() => picked('Q08'));

const cashW = computed(() => props.doc.current.weights[CASH] ?? 0);

// What each guardrail means for this portfolio specifically. Rules that are about
// picking or timing single trades are kept for when the respondent trades on their own.
const howHere = computed<Record<GuardrailId, string>>(() => ({
  quarterly_rebalance_locked: `只在每季檢查日（下一次見下方）和「跑掉太多」時調整，不因新聞臨時改動。`,
  auto_rebalance: '下方的兩條再平衡規則就是自動執行的：跌深時由規則買回，不需要自己決定何時加碼。',
  dca_enforced: `不要一次投入 ${usd(AMOUNT)}：分 4 季、每季投入 ${usd(AMOUNT / 4)}，每次都照當季目標比例買。`,
  reduce_initial_position: `先投入一半（${usd(AMOUNT / 2)}），另一半先放在現金；3 個月後確定能承受這樣的起伏，再投入剩下的。`,
  review_in_3_months: '3 個月後重新填一次問卷；分數變了，組合會跟著換到對應的那一組。',
  hide_daily_pnl: '這一頁只給週資料與年度報酬，不顯示每日損益。',
  hide_unrealized_pnl: '再平衡只看「比例」有沒有跑掉，不看哪一檔賺或賠，所以不需要盯帳面損益。',
  no_single_position_over_10pct: '組合裡都是一籃子的 ETF，單一公司的比重遠低於 10%；這條規則用在你另外自己挑的個股。',
  trade_cooldown_48h: '組合的交易由規則決定；這條規則用在你想額外、臨時下單的時候。',
  auto_stop_loss_rule: '組合本身不設停損，靠分散和再平衡控制風險；這條規則用在你另外自己挑的個股。',
  mandatory_thesis_review: '每季檢查日就是檢視的時間點：目標比例會用最新資料重算。',
  no_price_alerts: '再平衡看比例而不是價位，所以不需要設價格提醒。',
  pre_trade_checklist: '組合的交易由規則決定；這條規則用在你想額外、臨時下單的時候。',
}));
const labels = guardrailConfig.labels;
</script>

<template>
  <div class="mt-8 border-t border-slate-200 pt-6">
    <h3 class="text-lg font-semibold text-slate-900">這個組合跟{{ who }}的回答對得上嗎？</h3>

    <p class="mt-1 leading-relaxed text-slate-600">以投入 {{ usd(AMOUNT) }} 來算，最壞的情況大概是：</p>
    <div class="mt-3 grid gap-3 sm:grid-cols-3">
      <div class="rounded-lg bg-slate-50 p-4">
        <p class="text-xs text-slate-500">回測期間最慘的時候（{{ m.max_dd_trough }}）</p>
        <p class="mt-1 text-xl font-semibold text-rose-700 tabular-nums">−{{ usd(-m.max_drawdown * AMOUNT) }}</p>
        <p class="text-xs text-slate-500">從高點跌了 {{ pct(-m.max_drawdown) }}，{{ recovered ? `${recovered.slice(0, 7)} 回到原本高點` : '到現在還沒回到原本高點' }}</p>
      </div>
      <div class="rounded-lg bg-slate-50 p-4">
        <p class="text-xs text-slate-500">回測中最差的一年</p>
        <p class="mt-1 text-xl font-semibold tabular-nums" :class="m.worst_year < 0 ? 'text-rose-700' : 'text-slate-900'">
          {{ m.worst_year < 0 ? '−' : '+' }}{{ usd(Math.abs(m.worst_year) * AMOUNT) }}
        </p>
        <p class="text-xs text-slate-500">全年 {{ pct(m.worst_year) }}</p>
      </div>
      <div class="rounded-lg bg-slate-50 p-4">
        <p class="text-xs text-slate-500">模型估計：大約每 20 年遇到一次的壞年</p>
        <p class="mt-1 text-xl font-semibold tabular-nums" :class="badYear < 0 ? 'text-rose-700' : 'text-slate-900'">
          {{ badYear < 0 ? '−' : '+' }}{{ usd(Math.abs(badYear) * AMOUNT) }}
        </p>
        <p class="text-xs text-slate-500">全年 {{ pct(badYear) }}（只是估計，真實可能更糟）</p>
      </div>
    </div>

    <ul class="mt-4 space-y-3 text-sm leading-relaxed">
      <li v-if="limit !== null" class="rounded-lg border px-4 py-3" :class="withinLimit ? 'border-teal-200 bg-teal-50/50' : 'border-amber-200 bg-amber-50/60'">
        <p class="font-medium" :class="withinLimit ? 'text-teal-900' : 'text-amber-900'">
          {{ withinLimit ? '✓' : '!' }} {{ who }}說過：一年內帳面最多跌到 −{{ pct(limit, 0) }}，還能照原計畫持有。
        </p>
        <p class="mt-1 text-slate-600">
          <template v-if="withinLimit">
            上面最壞的情況（−{{ pct(worstLoss) }}）都在這個範圍內。
          </template>
          <template v-else>
            這個組合在回測裡最多跌了 {{ pct(-m.max_drawdown) }}，比{{ who }}說的 {{ pct(limit, 0) }} 還多。分數不只看這一題，還有財務能力和知識經驗；但如果真的跌到這裡會讓{{ who }}想賣，比較好的做法是事先說好不賣，或是把一部分錢留在現金、不放進這個組合。
          </template>
        </p>
      </li>
      <li v-if="reaction !== null" class="rounded-lg border px-4 py-3" :class="reaction >= 2 ? 'border-teal-200 bg-teal-50/50' : 'border-amber-200 bg-amber-50/60'">
        <p class="font-medium" :class="reaction >= 2 ? 'text-teal-900' : 'text-amber-900'">
          {{ reaction >= 2 ? '✓' : '!' }} 帳戶從 50 萬跌到 40 萬時，{{ who }}的第一個動作是「{{ ['全部出場', '賣掉一部分', '不動', '再買一些'][reaction] }}」。
        </p>
        <p class="mt-1 text-slate-600">
          <template v-if="reaction <= 1">
            再平衡的規則剛好相反：股票跌多了，它會賣掉公債<template v-if="cashW > 0">或用現金</template>、把股票買回目標比例。下跌時賣出，最容易把帳面虧損變成真的虧損，也錯過之後的反彈<template v-if="s.guardrails.length">；所以下面的護欄要幫{{ who }}把「跌了要不要賣」事先決定好</template>。
          </template>
          <template v-else-if="reaction === 2">
            這和再平衡的做法一致：跌了不賣，只把比例調回目標。
          </template>
          <template v-else>
            方向和再平衡一致，但規則只會買回「目標比例」，不會因為便宜就多買；超出目標的加碼要自己承擔集中的風險。
          </template>
        </p>
      </li>
    </ul>

    <div class="mt-5">
      <p class="text-sm font-medium text-slate-800">
        {{ owner }}護欄，放到這個組合裡是這樣做的：
      </p>
      <p v-if="!s.guardrails.length" class="mt-1 text-sm text-slate-500">{{ who }}的回答沒有觸發任何護欄，照下面的再平衡規則執行即可。</p>
      <ul v-else class="mt-2 grid gap-2 sm:grid-cols-2">
        <li v-for="g in s.guardrails" :key="g" class="rounded-lg border border-slate-200 px-4 py-3 text-sm">
          <p class="font-medium text-slate-900">{{ labels[g].title }}</p>
          <p class="mt-1 leading-relaxed text-slate-600">{{ howHere[g] }}</p>
        </li>
      </ul>
    </div>
  </div>
</template>
