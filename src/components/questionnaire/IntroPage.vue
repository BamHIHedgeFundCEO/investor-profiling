<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useSurveyStore } from '../../stores/survey';
import { runScenario, scenarios } from '../../lib/demo';
import { personas } from '../../lib/personas';
import { weights } from '../../lib/scoring/data';
import { loadIndex, loadScore } from '../../lib/robo/load';
import { productScore } from '../../lib/robo/rebalance';
import { pct, signedPct, TICKER_COLORS, tickerLabel } from '../../lib/robo/format';
import type { Weights } from '../../lib/robo/types';

const survey = useSurveyStore();

// The demonstration is for presenting the system, not for filling it in. It stays
// out of the cover unless the URL asks for it: /?demo
const demoVisible = typeof location !== 'undefined' && new URLSearchParams(location.search).has('demo');

// Cover content only. Nothing here is read by scoring.
const facts = ['約 10 分鐘', '三個部分＋選填 MBTI', '沒有標準答案', '結果會隨情緒變動'];

const parts = [
  { n: '01', title: '財務狀況', desc: '這筆錢是什麼錢、你的收入與負擔。決定你「能」承受多少風險。' },
  { n: '02', title: '情境與想法', desc: '市場下跌、朋友賺錢時，你實際會怎麼做。看出你「會」怎麼反應。' },
  { n: '03', title: '風險偏好與經驗', desc: '你能接受的波動範圍，以及走過的市場。確認你「想」承擔多少。' },
];

const outputs = [
  { icon: 'gauge', title: '有效風險分數', desc: '0–100 分，對應五種投資人類型，並隨情緒狀態調整。' },
  { icon: 'radar', title: '七項行為特徵', desc: '焦慮、損失趨避、過度自信、從眾、紀律、信心、處分效應。' },
  { icon: 'shield', title: '執行護欄', desc: '在你最想違背計畫的時候，擋住你的那幾條規則。' },
  { icon: 'pie', title: '投資組合與回測', desc: '依分數配置的組合、再平衡規則，以及 2021 年至今的回測與交易紀錄。' },
];

// The five investor types laid out on one scale, with the target volatility each
// band maps to (σ* = 5% + score/100 × 13%, the same rule as the engine).
const typeColor: Record<string, string> = {
  Conservative: '#0e7490',
  'Moderately Conservative': '#0f766e',
  Balanced: '#4d7c0f',
  Growth: '#b45309',
  Aggressive: '#be123c',
};
const sigma = (score: number) => 0.05 + (Math.min(score, 100) / 100) * 0.13;
const bands = weights.investor_types.map((t) => ({
  ...t,
  color: typeColor[t.id] ?? '#0f766e',
  range: `${pct(sigma(t.lo), 1)}–${pct(sigma(Math.min(t.hi, 100)), 1)}`,
}));

// Example investors: their type is scored live from their answers, never stored,
// and their portfolio is the same precomputed file their result page reads.
interface PersonaCard {
  score: number;
  typeId: string;
  typeZh: string;
  weights?: Weights;
  cagr?: number;
  maxDd?: number;
}
const cards = ref<Record<string, PersonaCard>>({});
const asOf = ref<string>('');

onMounted(async () => {
  loadIndex()
    .then((i) => (asOf.value = i.as_of))
    .catch(() => {});
  await Promise.all(
    personas.map(async (p) => {
      const s = (await runScenario(p)).scoring_layer;
      const zh = weights.investor_types.find((t) => t.id === s.investor_type)?.zh ?? s.investor_type;
      cards.value = { ...cards.value, [p.id]: { score: s.effective_risk, typeId: s.investor_type, typeZh: zh } };
      try {
        const doc = await loadScore(productScore(s.effective_risk));
        cards.value = {
          ...cards.value,
          [p.id]: {
            ...cards.value[p.id]!,
            weights: doc.current.weights,
            cagr: doc.backtest.metrics.cagr,
            maxDd: doc.backtest.metrics.max_drawdown,
          },
        };
      } catch {
        // The card still shows the type; the portfolio is on the result page.
      }
    }),
  );
});

const sortedWeights = (w: Weights) =>
  Object.entries(w)
    .filter(([, v]) => v >= 0.005)
    .sort((a, b) => b[1] - a[1]);

// Persona markers on the spectrum, placed by their live score.
const markers = computed(() =>
  personas
    .map((p) => ({ id: p.id, name: p.name, card: cards.value[p.id] }))
    .filter((m): m is { id: string; name: string; card: PersonaCard } => !!m.card),
);

function scrollToExamples() {
  document.getElementById('examples')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}
</script>

<template>
  <div class="text-center">
    <!-- Hero -->
    <section class="relative isolate overflow-hidden">
      <div class="hero-bg absolute inset-0 -z-10" aria-hidden="true" />
      <div class="mx-auto max-w-4xl px-5 pt-16 pb-14 sm:pt-24 sm:pb-20">
        <p class="fade-up inline-flex items-center gap-2 rounded-full border border-teal-700/15 bg-white/70 px-3.5 py-1 text-xs font-medium tracking-wide text-teal-800 backdrop-blur">
          <span class="size-1.5 rounded-full bg-teal-600" />
          數位投資人風險畫像 · Digital Investor Profiling
        </p>
        <h1 class="fade-up delay-1 mt-6 font-serif text-4xl leading-[1.15] font-bold tracking-tight text-slate-900 sm:text-6xl">
          了解你的<br />
          <span class="text-gradient">投資風險輪廓</span>
        </h1>
        <p class="fade-up delay-2 mx-auto mt-6 max-w-2xl text-base text-balance leading-relaxed text-slate-600 sm:text-lg">
          從財務條件、面對市場的反應、風險偏好三個面向，產生一份會隨情緒狀態變化的風險畫像，
          再依分數配置投資組合，並附上幫你守住計畫的再平衡規則。
        </p>

        <div class="fade-up delay-3 mt-9 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            class="group inline-flex items-center gap-2 rounded-full bg-slate-900 px-7 py-3.5 font-medium text-white shadow-lg shadow-slate-900/15 transition hover:bg-teal-800 focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:ring-offset-2 focus-visible:outline-none"
            @click="survey.start()"
          >
            {{ survey.hasProgress ? '繼續上次作答' : '開始填寫' }}
            <span class="transition group-hover:translate-x-0.5" aria-hidden="true">→</span>
          </button>
          <button
            type="button"
            class="rounded-full border border-slate-300 bg-white/70 px-6 py-3.5 font-medium text-slate-700 backdrop-blur transition hover:border-slate-400 hover:bg-white"
            @click="scrollToExamples"
          >
            先看五位範例
          </button>
        </div>
        <button
          v-if="survey.hasProgress"
          type="button"
          class="mt-3 text-sm text-slate-500 underline-offset-4 hover:text-slate-700 hover:underline"
          @click="survey.reset()"
        >
          清除並重新開始
        </button>

        <ul class="fade-up delay-4 mt-8 flex flex-wrap justify-center gap-x-5 gap-y-2 text-sm text-slate-500">
          <li v-for="f in facts" :key="f" class="flex items-center gap-1.5">
            <svg viewBox="0 0 20 20" class="size-4 text-teal-600" fill="currentColor" aria-hidden="true">
              <path d="M8.1 14.3 4 10.2l1.4-1.4 2.7 2.6 6.5-6.5L16 6.3z" />
            </svg>
            {{ f }}
          </li>
        </ul>

        <!-- Risk spectrum: one scale, five types, five example investors on it -->
        <div class="fade-up delay-5 mx-auto mt-14 max-w-3xl rounded-3xl border border-white/80 bg-white/75 p-5 text-left shadow-xl shadow-slate-900/5 ring-1 ring-slate-900/5 backdrop-blur sm:p-7">
          <div class="flex flex-wrap items-baseline justify-between gap-2">
            <p class="text-sm font-semibold text-slate-900">風險分數 0–100 → 目標波動 5%–18%</p>
            <p class="text-xs text-slate-500">分數越高，配置越偏向股票與主題型 ETF</p>
          </div>
          <div class="relative mt-10">
            <div class="flex h-3 overflow-hidden rounded-full">
              <div v-for="b in bands" :key="b.id" class="flex-1" :style="{ background: b.color }" />
            </div>
            <button
              v-for="m in markers"
              :key="m.id"
              type="button"
              class="group absolute -top-8 -translate-x-1/2 focus-visible:outline-none"
              :style="{ left: `${Math.min(Math.max(m.card.score, 2), 98)}%` }"
              :title="`${m.name}・${m.card.typeZh}・${m.card.score.toFixed(1)} 分`"
              @click="survey.loadDemo(m.id)"
            >
              <span
                class="flex size-7 items-center justify-center rounded-full border-2 border-white text-xs font-semibold text-white shadow-md transition group-hover:scale-110 group-focus-visible:ring-2 group-focus-visible:ring-teal-600"
                :style="{ background: typeColor[m.card.typeId] }"
              >
                {{ m.name.slice(0, 1) }}
              </span>
              <span class="mx-auto mt-0.5 block h-2.5 w-px bg-slate-400" />
            </button>
          </div>
          <div class="mt-3 grid grid-cols-5 gap-1 text-center">
            <div v-for="b in bands" :key="b.id">
              <p class="text-[11px] font-semibold whitespace-nowrap sm:text-sm" :style="{ color: b.color }">{{ b.zh }}</p>
              <p class="mt-0.5 hidden text-[11px] text-slate-400 tabular-nums sm:block">σ {{ b.range }}</p>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- Three parts -->
    <section class="mx-auto max-w-5xl px-5 py-16 sm:py-20">
      <p class="eyebrow">問卷結構</p>
      <h2 class="section-title">十分鐘，三個面向</h2>
      <p class="mx-auto mt-3 max-w-xl text-balance text-slate-500">能承受、會怎麼做、想承擔多少——三者取最保守的一個，才是你的基準風險。</p>
      <ol class="mt-10 grid gap-4 sm:grid-cols-3">
        <li v-for="p in parts" :key="p.n" class="card relative overflow-hidden p-7 text-left">
          <span class="absolute -top-3 right-3 font-serif text-7xl font-bold text-teal-700/[0.07] select-none" aria-hidden="true">{{ p.n }}</span>
          <span class="font-serif text-sm font-bold text-teal-700">{{ p.n }}</span>
          <p class="mt-3 text-lg font-semibold text-slate-900">{{ p.title }}</p>
          <p class="mt-2 text-sm leading-relaxed text-slate-500">{{ p.desc }}</p>
        </li>
      </ol>
    </section>

    <!-- What you get -->
    <section class="border-y border-slate-200/70 bg-white">
      <div class="mx-auto max-w-5xl px-5 py-16 sm:py-20">
        <p class="eyebrow">你的報告</p>
        <h2 class="section-title">填完你會拿到</h2>
        <ul class="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <li v-for="o in outputs" :key="o.title" class="rounded-2xl bg-slate-50 p-6 text-left ring-1 ring-slate-200/70">
            <span class="flex size-10 items-center justify-center rounded-xl bg-teal-700 text-white">
              <svg v-if="o.icon === 'gauge'" viewBox="0 0 24 24" class="size-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
                <path d="M4 16a8 8 0 1 1 16 0" /><path d="m12 16 4-5" />
              </svg>
              <svg v-else-if="o.icon === 'radar'" viewBox="0 0 24 24" class="size-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true">
                <path d="M12 3 20.5 9.2 17.3 19H6.7L3.5 9.2z" /><path d="M12 8l3.5 2.5-1.3 4H9.8l-1.3-4z" />
              </svg>
              <svg v-else-if="o.icon === 'shield'" viewBox="0 0 24 24" class="size-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true">
                <path d="M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6z" /><path d="m9 12 2 2 4-4" stroke-linecap="round" />
              </svg>
              <svg v-else viewBox="0 0 24 24" class="size-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true">
                <path d="M12 3a9 9 0 1 0 9 9h-9z" /><path d="M15 3.5A9 9 0 0 1 20.5 9H15z" />
              </svg>
            </span>
            <p class="mt-4 font-semibold text-slate-900">{{ o.title }}</p>
            <p class="mt-1.5 text-sm leading-relaxed text-slate-500">{{ o.desc }}</p>
          </li>
        </ul>
      </div>
    </section>

    <!-- Example investors. Each opens a full result page (profile, portfolio,
         rebalancing, backtest) computed from the persona's answers by the same
         engine a respondent goes through. -->
    <section id="examples" class="mx-auto max-w-6xl scroll-mt-6 px-5 py-16 sm:py-20">
      <p class="eyebrow">範例投資人</p>
      <h2 class="section-title">五位投資人，五種配置</h2>
      <p class="mx-auto mt-3 max-w-xl text-balance text-slate-500">每一位都由同一套問卷引擎計分。點進去看完整報告、再平衡規則與歷史回測。</p>

      <ul class="mt-10 flex flex-wrap justify-center gap-4">
        <li v-for="p in personas" :key="p.id" class="w-full sm:w-[calc(50%-0.5rem)] lg:w-[calc(33.333%-0.7rem)]">
          <button
            type="button"
            class="card group flex h-full w-full flex-col p-6 text-left transition hover:-translate-y-0.5 hover:shadow-lg hover:shadow-slate-900/5 focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:outline-none"
            @click="survey.loadDemo(p.id)"
          >
            <span class="flex items-center gap-3">
              <span
                class="flex size-11 shrink-0 items-center justify-center rounded-full text-lg font-semibold text-white"
                :style="{ background: cards[p.id] ? typeColor[cards[p.id]!.typeId] : '#94a3b8' }"
              >
                {{ p.name.slice(0, 1) }}
              </span>
              <span class="min-w-0">
                <span class="block text-lg font-semibold text-slate-900">{{ p.name }}</span>
                <span v-if="cards[p.id]" class="block text-xs font-medium" :style="{ color: typeColor[cards[p.id]!.typeId] }">
                  {{ cards[p.id]!.typeZh }}・{{ cards[p.id]!.score.toFixed(1) }} 分
                </span>
                <span v-else class="block h-4 w-24 animate-pulse rounded bg-slate-100" />
              </span>
            </span>
            <span class="mt-4 block text-sm leading-relaxed text-slate-500">{{ p.desc }}</span>

            <span class="mt-auto block pt-5">
              <template v-if="cards[p.id]?.weights">
                <span class="flex h-2.5 overflow-hidden rounded-full bg-slate-100">
                  <span
                    v-for="[t, w] in sortedWeights(cards[p.id]!.weights!)"
                    :key="t"
                    :style="{ width: `${w * 100}%`, background: TICKER_COLORS[t] }"
                    :title="`${tickerLabel(t)} ${pct(w)}`"
                  />
                </span>
                <span class="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600">
                  <span v-for="[t, w] in sortedWeights(cards[p.id]!.weights!).slice(0, 3)" :key="t" class="flex items-center gap-1">
                    <span class="size-2 rounded-full" :style="{ background: TICKER_COLORS[t] }" />
                    {{ tickerLabel(t) }} <span class="tabular-nums text-slate-400">{{ pct(w, 0) }}</span>
                  </span>
                </span>
                <span class="mt-4 grid grid-cols-2 gap-2 border-t border-slate-100 pt-3">
                  <span>
                    <span class="block text-[11px] text-slate-400">回測年化報酬</span>
                    <span class="block font-semibold text-slate-900 tabular-nums">{{ signedPct(cards[p.id]!.cagr!) }}</span>
                  </span>
                  <span>
                    <span class="block text-[11px] text-slate-400">最大回撤</span>
                    <span class="block font-semibold text-slate-900 tabular-nums">{{ pct(cards[p.id]!.maxDd!) }}</span>
                  </span>
                </span>
              </template>
              <span v-else class="block h-2.5 animate-pulse rounded-full bg-slate-100" />
              <span class="mt-4 flex items-center gap-1 text-sm font-medium text-teal-700">
                看{{ p.name }}的投資組合
                <span class="transition group-hover:translate-x-0.5" aria-hidden="true">→</span>
              </span>
            </span>
          </button>
        </li>
      </ul>
    </section>

    <!-- Closing call to action -->
    <section class="mx-auto max-w-5xl px-5 pb-16">
      <div class="relative isolate overflow-hidden rounded-3xl bg-slate-900 px-6 py-14 text-white sm:py-16">
        <div class="cta-glow absolute inset-0 -z-10" aria-hidden="true" />
        <h2 class="font-serif text-2xl font-bold sm:text-3xl">換你了</h2>
        <p class="mx-auto mt-3 max-w-md text-slate-300">沒有標準答案。選最接近你真實反應的選項，十分鐘後拿到屬於你的配置。</p>
        <button
          type="button"
          class="mt-8 inline-flex items-center gap-2 rounded-full bg-white px-7 py-3.5 font-medium text-slate-900 transition hover:bg-teal-50 focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-slate-900 focus-visible:outline-none"
          @click="survey.start()"
        >
          {{ survey.hasProgress ? '繼續上次作答' : '開始填寫' }} <span aria-hidden="true">→</span>
        </button>
      </div>

      <!-- Demo entry. Pre-recorded responses, scored offline: a demonstration must not
           depend on the venue's network or on anyone typing 25 answers live.
           Hidden unless the URL asks for it (?demo), so a respondent never sees a
           set of buttons that fill the questionnaire for them. -->
      <div v-if="demoVisible" class="mt-10 border-t border-slate-200 pt-4">
        <p class="text-xs text-slate-400">展示模式（預錄資料，不需填答，離線計算）</p>
        <div class="mt-2 flex flex-wrap justify-center gap-2">
          <button
            v-for="s in scenarios"
            :key="s.id"
            type="button"
            class="rounded-md border border-slate-300 px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100"
            :title="s.desc"
            @click="survey.loadDemo(s.id)"
          >
            {{ s.name }}
          </button>
        </div>
      </div>

      <p class="mt-10 text-xs leading-relaxed text-slate-400">
        <template v-if="asOf">市場資料截至 {{ asOf }}。</template>回測與配置為課程專題展示，不構成投資建議；過去績效不代表未來報酬。
      </p>
    </section>
  </div>
</template>

<style scoped>
@reference "../../style.css";

.hero-bg {
  background:
    radial-gradient(60rem 28rem at 50% -6rem, rgb(20 184 166 / 0.16), transparent 70%),
    radial-gradient(30rem 20rem at 85% 30%, rgb(14 116 144 / 0.08), transparent 70%),
    radial-gradient(30rem 20rem at 10% 60%, rgb(180 83 9 / 0.05), transparent 70%),
    linear-gradient(to bottom, #ffffff, #f8fafc);
}
.hero-bg::after {
  content: '';
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgb(15 23 42 / 0.07) 1px, transparent 1px);
  background-size: 22px 22px;
  mask-image: radial-gradient(ellipse 70% 60% at 50% 30%, #000 30%, transparent 80%);
}
.cta-glow {
  background:
    radial-gradient(30rem 16rem at 50% 0%, rgb(20 184 166 / 0.35), transparent 70%),
    radial-gradient(20rem 12rem at 90% 100%, rgb(190 18 60 / 0.18), transparent 70%);
}
.text-gradient {
  background: linear-gradient(100deg, #0f766e 10%, #0e7490 45%, #b45309 95%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.eyebrow {
  @apply text-xs font-semibold tracking-[0.2em] text-teal-700 uppercase;
}
.section-title {
  @apply mt-3 font-serif text-3xl font-bold text-slate-900 sm:text-4xl;
}
.card {
  @apply rounded-2xl border border-slate-200/80 bg-white;
}
.fade-up {
  animation: fade-up 0.7s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
.delay-1 { animation-delay: 0.06s; }
.delay-2 { animation-delay: 0.12s; }
.delay-3 { animation-delay: 0.18s; }
.delay-4 { animation-delay: 0.24s; }
.delay-5 { animation-delay: 0.32s; }
@keyframes fade-up {
  from { opacity: 0; transform: translateY(12px); }
  to { opacity: 1; transform: none; }
}
@media (prefers-reduced-motion: reduce) {
  .fade-up { animation: none; }
}
</style>
