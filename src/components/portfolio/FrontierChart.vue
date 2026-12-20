<script setup lang="ts">
// Where this portfolio sits: the 7 ETFs, the frontier they allow on their own, the
// better set once cash is added (capital market line), and "you are here".
// Everything comes from index.json's frontier, computed by export_web.py from the
// same Black-Litterman estimate the portfolios were chosen with.
import { computed } from 'vue';
import { use } from 'echarts/core';
import { LineChart, ScatterChart } from 'echarts/charts';
import { GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import VChart from 'vue-echarts';
import 'vue-echarts/style.css';
import type { RoboIndex, ScoreDoc } from '../../lib/robo/types';
import { TICKER_COLORS } from '../../lib/robo/format';

use([LineChart, ScatterChart, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, CanvasRenderer]);

const props = defineProps<{ index: RoboIndex; doc: ScoreDoc; who: string }>();
const f = computed(() => props.index.frontier);
const p100 = (v: number) => +(v * 100).toFixed(2);
const xy = (pts: [number, number][]) => pts.map(([v, r]) => [p100(v), p100(r)]);

const option = computed(() => {
  const me = props.doc.current;
  const maxX = Math.ceil((Math.max(...f.value.assets.map((a) => a.vol)) * 100 + 2) / 5) * 5;
  return {
    animationDuration: 400,
    grid: { left: 48, right: 16, top: 44, bottom: 44 },
    legend: { top: 0, itemWidth: 18, textStyle: { color: '#475569', fontSize: 11 }, data: ['只用 7 檔 ETF', '加入現金後'] },
    tooltip: {
      trigger: 'item',
      formatter: (p: { seriesName: string; data: { name?: string; value: number[] } | number[] }) => {
        const d = Array.isArray(p.data) ? { value: p.data } : p.data;
        const head = d.name ?? p.seriesName;
        return `${head}<br/>每年起伏 ${d.value[0]!.toFixed(1)}%・預期報酬 ${d.value[1]!.toFixed(1)}%`;
      },
    },
    xAxis: {
      type: 'value',
      name: '每年起伏（波動）',
      nameLocation: 'middle',
      nameGap: 28,
      nameTextStyle: { color: '#64748b', fontSize: 11 },
      min: 0,
      max: maxX,
      axisLabel: { color: '#64748b', formatter: '{value}%' },
      splitLine: { lineStyle: { color: '#f1f5f9' } },
    },
    yAxis: {
      type: 'value',
      name: '預期年報酬',
      nameTextStyle: { color: '#64748b', fontSize: 11, align: 'left' },
      min: 0,
      axisLabel: { color: '#64748b', formatter: '{value}%' },
      splitLine: { lineStyle: { color: '#f1f5f9' } },
    },
    series: [
      {
        name: '只用 7 檔 ETF',
        type: 'line',
        showSymbol: false,
        smooth: true,
        lineStyle: { color: '#94a3b8', width: 1.5, type: 'dashed' },
        itemStyle: { color: '#94a3b8' },
        data: xy(f.value.risky),
        tooltip: { show: false },
      },
      {
        name: '加入現金後',
        type: 'line',
        showSymbol: false,
        lineStyle: { color: '#0f766e', width: 2.5 },
        itemStyle: { color: '#0f766e' },
        data: xy(f.value.efficient),
        tooltip: { show: false },
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { color: '#0f766e', type: 'dotted', width: 1 },
          label: { show: false },
          data: [{ xAxis: p100(props.doc.target_vol) }],
        },
      },
      {
        name: '資產',
        type: 'scatter',
        symbolSize: 9,
        data: [
          { name: '現金（國庫券）', value: [0, p100(f.value.rf)], itemStyle: { color: TICKER_COLORS.CASH } },
          ...f.value.assets.map((a) => ({ name: a.ticker, value: [p100(a.vol), p100(a.ret)], itemStyle: { color: TICKER_COLORS[a.ticker] } })),
        ],
        label: { show: true, position: 'right', fontSize: 10, color: '#475569', formatter: (p: { name: string }) => (p.name.startsWith('現金') ? '現金' : p.name) },
      },
      {
        name: '最佳風險組合',
        type: 'scatter',
        symbol: 'diamond',
        symbolSize: 12,
        itemStyle: { color: '#ffffff', borderColor: '#0f766e', borderWidth: 2 },
        data: [{ name: '最佳風險組合（夏普比率最高）', value: [p100(f.value.tangency.vol), p100(f.value.tangency.ret)] }],
      },
      {
        name: 'me',
        type: 'scatter',
        symbol: 'path://M12 2l2.9 6.3 6.9.7-5.2 4.6 1.5 6.8L12 17l-6.1 3.4 1.5-6.8L2.2 9l6.9-.7z',
        symbolSize: 24,
        z: 10,
        itemStyle: { color: '#f59e0b', borderColor: '#ffffff', borderWidth: 1.5 },
        data: [{ name: `${props.who}的組合`, value: [p100(me.exp_vol), p100(me.exp_return)] }],
        label: { show: true, position: 'top', distance: 6, formatter: `${props.who}在這裡`, fontSize: 12, fontWeight: 'bold', color: '#b45309' },
      },
    ],
  };
});
</script>

<template>
  <div>
    <div class="h-80 w-full">
      <VChart :option="option" autoresize :aria-label="`效率前緣：${who}的組合位置`" />
    </div>
  </div>
</template>
