<template>
  <div class="frame-gap-chart">
    <div class="chart-header">
      <h4>{{ cameraId }}</h4>
      <div class="chart-legend">
        <span class="legend-item"><span class="legend-dot dot-green"></span> 正常</span>
        <span class="legend-item"><span class="legend-dot dot-warning"></span> 掉帧 (>1.5x)</span>
        <span class="legend-item"><span class="legend-dot dot-critical"></span> 严重 (>3x)</span>
        <span class="legend-item"><span class="legend-dot dot-blue"></span> 插值 (<5ms)</span>
      </div>
    </div>
    <div ref="chartRef" class="chart-container"></div>
    <div class="chart-stats">
      <div class="stat-group">
        <span class="stat-label">总帧数</span>
        <span class="stat-value">{{ stats.totalFrames }}</span>
      </div>
      <div class="stat-group">
        <span class="stat-label">预期帧</span>
        <span class="stat-value">{{ stats.expectedFrames }}</span>
      </div>
      <div class="stat-group">
        <span class="stat-label">丢失</span>
        <span class="stat-value stat-bad" v-if="stats.lossPct > 10">{{ stats.lossPct.toFixed(1) }}%</span>
        <span class="stat-value stat-warn" v-else-if="stats.lossPct > 5">{{ stats.lossPct.toFixed(1) }}%</span>
        <span class="stat-value stat-good" v-else>{{ stats.lossPct.toFixed(1) }}%</span>
      </div>
      <div class="stat-group">
        <span class="stat-label">掉帧次数</span>
        <span class="stat-value stat-warn">{{ stats.droppedCount }}</span>
      </div>
      <div class="stat-group">
        <span class="stat-label">插值次数</span>
        <span class="stat-value stat-bad" v-if="stats.interpolationCount > 0">{{ stats.interpolationCount }}</span>
        <span class="stat-value stat-good" v-else>0</span>
      </div>
      <div class="stat-group">
        <span class="stat-label">平均帧距</span>
        <span class="stat-value">{{ stats.meanGap }}ms</span>
      </div>
      <div class="stat-group">
        <span class="stat-label">最大帧距</span>
        <span class="stat-value stat-warn">{{ stats.maxGap }}ms</span>
      </div>
      <div class="stat-group">
        <span class="stat-label">帧距抖动</span>
        <span class="stat-value">{{ stats.gapJitter }}</span>
      </div>
      <div class="stat-group">
        <span class="stat-label">质量标签</span>
        <quality-badge :label="stats.qualityLabel" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch, computed } from 'vue'
import * as echarts from 'echarts'
import QualityBadge from '../components/QualityBadge.vue'

const props = defineProps<{
  cameraId: string
  gaps: Array<{ frame: number; gap_ms: number; time_s: number }>
  nominalGapMs: number
  totalFrames: number
  nominalFps: number
  qualityLabel?: string
  meanGapMs?: number
  maxGapMs?: number
  largeGapCount?: number
  interpolationCount?: number
  lossPct?: number
  gapJitter?: number
}>()

const chartRef = ref<HTMLElement | null>(null)
let chart: echarts.ECharts | null = null

const stats = computed(() => {
  const gaps = props.gaps.map(g => g.gap_ms)
  const nominalGap = props.nominalGapMs
  const dropThreshold = nominalGap * 1.5
  const interpThreshold = 5.0

  const droppedCount = gaps.filter(g => g > dropThreshold).length
  const interpCount = gaps.filter(g => g < interpThreshold).length

  const meanGap = gaps.length > 0 ? gaps.reduce((a, b) => a + b, 0) / gaps.length : 0
  const maxGap = gaps.length > 0 ? Math.max(...gaps) : 0
  const gapStd = gaps.length > 0 ? Math.sqrt(gaps.reduce((s, g) => s + (g - meanGap) ** 2, 0) / gaps.length) : 0

  const totalDurationMs = gaps.reduce((a, b) => a + b, 0)
  const expectedInSpan = nominalGap > 0 ? totalDurationMs / nominalGap : props.totalFrames
  const missing = Math.max(0, expectedInSpan - props.totalFrames)
  const lossPct = expectedInSpan > 0 ? (missing / expectedInSpan * 100) : 0
  const gapJitter = meanGap > 0 ? (gapStd / meanGap).toFixed(3) : '0'

  return {
    totalFrames: props.totalFrames,
    expectedFrames: Math.round(expectedInSpan),
    meanGap: meanGap.toFixed(1),
    maxGap: maxGap.toFixed(1),
    lossPct,
    droppedCount,
    interpolationCount: interpCount,
    gapJitter,
    qualityLabel: props.qualityLabel || 'normal',
  }
})

function renderChart() {
  if (!chartRef.value) return
  if (!chart) {
    chart = echarts.init(chartRef.value)
  }

  const nominalGap = props.nominalGapMs
  const dropThreshold = nominalGap * 1.5
  const criticalThreshold = nominalGap * 3.0
  const interpThreshold = 5.0

  const frames = props.gaps.map(g => g.frame)
  const gaps = props.gaps.map(g => g.gap_ms)

  // Color each point based on gap size
  const colors = gaps.map(g => {
    if (g < interpThreshold) return '#3498db'  // blue: interpolation
    if (g > criticalThreshold) return '#e74c3c' // red: critical
    if (g > dropThreshold) return '#f39c12'     // orange: warning
    return '#27ae60'  // green: normal
  })

  const option = {
    grid: { top: 10, right: 20, bottom: 35, left: 65 },
    xAxis: {
      type: 'category',
      name: '帧序号',
      nameLocation: 'center',
      nameGap: 25,
      data: frames,
      axisLine: { lineStyle: { color: '#ddd' } },
      axisLabel: { color: '#666', fontSize: 10 },
    },
    yAxis: {
      type: 'value',
      name: '帧间隔 (ms)',
      nameLocation: 'center',
      nameGap: 40,
      min: 0,
      max: Math.min(Math.max(...gaps, nominalGap * 2.5), nominalGap * 6),
      axisLine: { lineStyle: { color: '#ddd' } },
      axisLabel: { color: '#666', fontSize: 10, formatter: '{value}ms' },
      splitLine: { lineStyle: { color: '#f0f0f0' } },
    },
    dataZoom: [{
      type: 'slider',
      xAxisIndex: 0,
      height: 18,
      bottom: 0,
      showDetail: false,
      borderColor: '#ddd',
      fillerColor: '#e8f4fd',
      handleStyle: { color: '#2c7da0' },
    }, {
      type: 'inside',
      xAxisIndex: 0,
      zoomOnMouseWheel: true,
      moveOnMouseMove: true,
    }],
    series: [{
      type: 'scatter',
      data: frames.map((f, i) => ({
        value: [f, gaps[i]],
        itemStyle: { color: colors[i] },
      })),
      symbolSize: 3,
      emphasis: {
        itemStyle: { symbolSize: 7, borderColor: '#333', borderWidth: 1 },
      },
    }],
    tooltip: {
      trigger: 'item',
      formatter: (p: any) => {
        const val = p.data.value
        const ratio = (val[1] / nominalGap).toFixed(1)
        let tag = '正常'
        if (val[1] < interpThreshold) tag = '插值'
        else if (val[1] > criticalThreshold) tag = '严重'
        else if (val[1] > dropThreshold) tag = '掉帧'
        return `<b>帧 #${val[0]}</b><br/>帧间隔: ${val[1].toFixed(1)}ms<br/>预期: ${nominalGap.toFixed(0)}ms (${ratio}x)<br/>状态: ${tag}`
      },
    },
    markLine: {
      silent: true,
      symbol: 'none',
      data: [
        { yAxis: nominalGap, label: { formatter: `正常 ${nominalGap.toFixed(0)}ms`, position: 'end' }, lineStyle: { color: '#27ae60', type: 'dashed', width: 1 } },
        { yAxis: dropThreshold, label: { formatter: `掉帧阈值 ${dropThreshold.toFixed(0)}ms`, position: 'end' }, lineStyle: { color: '#f39c12', type: 'dotted', width: 1 } },
        { yAxis: criticalThreshold, label: { formatter: `严重阈值 ${criticalThreshold.toFixed(0)}ms`, position: 'end' }, lineStyle: { color: '#e74c3c', type: 'dotted', width: 1 } },
      ],
    },
  }

  chart.setOption(option, true)
}

function handleResize() {
  chart?.resize()
}

onMounted(() => {
  renderChart()
  window.addEventListener('resize', handleResize)
})

watch(() => props.gaps, () => {
  renderChart()
}, { deep: true })

onMounted(() => {
  return () => {
    window.removeEventListener('resize', handleResize)
    chart?.dispose()
  }
})
</script>

<style scoped>
.frame-gap-chart { margin: 12px 0; background: #fafbfc; border-radius: 8px; padding: 12px; }
.chart-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.chart-header h4 { font-size: 14px; color: #2c7da0; margin: 0; }
.chart-legend { display: flex; gap: 12px; font-size: 11px; color: #666; }
.legend-item { display: flex; align-items: center; gap: 3px; }
.legend-dot { width: 8px; height: 8px; border-radius: 50%; }
.dot-green { background: #27ae60; }
.dot-warning { background: #f39c12; }
.dot-critical { background: #e74c3c; }
.dot-blue { background: #3498db; }
.chart-container { width: 100%; height: 220px; }
.chart-stats {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 11px;
  color: #666;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid #eee;
}
.stat-group {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 4px 8px;
  background: white;
  border-radius: 6px;
  min-width: 60px;
}
.stat-label { font-size: 10px; color: #999; margin-bottom: 2px; }
.stat-value { font-size: 13px; font-weight: 600; color: #333; }
.stat-good { color: #27ae60 !important; }
.stat-warn { color: #f39c12 !important; }
.stat-bad { color: #e74c3c !important; }
</style>
