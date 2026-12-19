<script setup lang="ts">
import IntroPage from './components/questionnaire/IntroPage.vue';
import StagePage from './components/questionnaire/StagePage.vue';
import MbtiPage from './components/questionnaire/MbtiPage.vue';
import StepNav from './components/questionnaire/StepNav.vue';
import DemoBar from './components/debug/DemoBar.vue';
import { defineAsyncComponent } from 'vue';
// Loaded on demand so the questionnaire does not ship the charting library.
const ReportPage = defineAsyncComponent(() => import('./components/report/ReportPage.vue'));
import { useSurveyStore } from './stores/survey';

const survey = useSurveyStore();
</script>

<template>
  <div class="min-h-screen bg-slate-50 font-sans text-slate-800 antialiased">
    <header class="border-b border-slate-200/80 bg-white/90 backdrop-blur">
      <div class="mx-auto flex h-14 max-w-5xl items-center justify-center gap-2.5 px-4 sm:px-6">
        <svg viewBox="0 0 32 32" class="size-7" aria-hidden="true">
          <rect width="32" height="32" rx="8" fill="#0f766e" />
          <path d="M7 22l6-7 5 4 7-9" stroke="white" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
        <span class="font-semibold tracking-wide text-slate-900">理財機器人</span>
        <span class="hidden h-4 w-px bg-slate-200 sm:block" />
        <span class="hidden text-sm text-slate-400 sm:inline">Digital Investor Profiling</span>
      </div>
      <div v-if="survey.step !== 'intro'" class="lg:hidden"><StepNav mode="bar" /></div>
      <DemoBar />
    </header>

    <!-- The cover is full-bleed; every other step sits in the narrow reading column. -->
    <main v-if="survey.step === 'intro'">
      <IntroPage />
    </main>
    <main v-else class="mx-auto w-full max-w-5xl px-4 pt-6 pb-10 sm:px-6 lg:pt-10">
      <div class="lg:grid lg:grid-cols-[13rem_minmax(0,1fr)] lg:gap-10">
        <aside class="hidden lg:block">
          <StepNav mode="list" />
        </aside>
        <section class="mx-auto lg:mx-0" :class="survey.step === 'result' ? 'max-w-3xl' : 'max-w-2xl'">
          <StagePage v-if="typeof survey.step === 'number'" :key="survey.step" :stage="survey.step" />
          <MbtiPage v-else-if="survey.step === 'mbti'" />
          <ReportPage v-else-if="survey.profile" :profile="survey.profile" />
          <MbtiPage v-else />
        </section>
      </div>
    </main>
  </div>
</template>
