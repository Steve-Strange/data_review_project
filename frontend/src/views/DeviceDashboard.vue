<template>
  <div>
    <h2 class="page-title">设备健康看板</h2>
    <div v-if="loading && devices.length === 0" class="loading">加载中...</div>
    <div v-if="error" class="error-msg">{{ error }}</div>

    <div class="device-grid">
      <div v-for="d in devices" :key="d.device_sn" class="device-card" :class="'status-' + d.status" @click="showDeviceDetail(d.device_sn)">
        <div class="device-header">
          <span class="status-dot" :class="d.status"></span>
          <span class="device-sn">{{ d.device_sn }}</span>
        </div>
        <div class="device-info">
          <div class="info-row"><span class="label">状态</span><span>{{ statusCn(d.status) }}</span></div>
          <div class="info-row"><span class="label">最后心跳</span><span>{{ fmtTime(d.last_heartbeat) }}</span></div>
          <div class="info-row"><span class="label">会话数</span><span>{{ d.total_sessions }}</span></div>
          <div class="info-row"><span class="label">有异常</span><span>{{ d.sessions_with_issues }}</span></div>
        </div>
        <div class="device-actions">
          <router-link :to="`/sessions?device_sn=${d.device_sn}`" class="btn btn-sm" @click.stop>查看会话</router-link>
          <span class="expand-hint" :class="{ active: selectedSn === d.device_sn }">点击展开详情</span>
        </div>
      </div>
    </div>
    <div v-if="devices.length === 0 && !loading && !error" class="empty">暂无设备数据</div>

    <!-- 实时告警 -->
    <div class="alerts-section" v-if="activeAlerts.length > 0">
      <div class="alerts-title">🔔 实时告警 ({{ activeAlerts.length }})</div>
      <div class="alerts-list">
        <div class="alert-item" v-for="a in activeAlerts" :key="a.id">
          <span class="alert-device">{{ a.device_sn }}</span>
          <span class="alert-msg">{{ a.message }}</span>
          <span class="alert-severity" :class="'sev-' + a.severity">{{ a.severity }}</span>
          <span class="alert-time">{{ fmtTime(a.triggered_at) }}</span>
        </div>
      </div>
    </div>

    <!-- 设备详情面板 -->
    <div v-if="selectedSn" class="detail-panel card" ref="detailPanel">
      <div class="detail-header">
        <div class="flex-between">
          <h3 class="detail-title">{{ selectedSn }} 健康与审核分析</h3>
          <button class="btn-close" @click="closeDetail">×</button>
        </div>
        <div v-if="chartLoading" class="chart-loading">加载中...</div>
        <template v-else-if="chartData">
          <div class="chart-row">
            <div class="chart-box">
              <div class="chart-title">实时健康趋势 (FPS)</div>
              <div ref="healthChart" class="echarts-container"></div>
            </div>
            <div class="chart-box">
              <div class="chart-title">历史审核质量分布</div>
              <div ref="qualityChart" class="echarts-container"></div>
            </div>
          </div>
          <div class="alerts-section" v-if="chartData.recent_alerts.length > 0">
            <h4>告警历史 (最近10条)</h4>
            <div class="alert-item" v-for="a in chartData.recent_alerts" :key="a.id">
              <span class="alert-severity" :class="'sev-' + a.severity">{{ a.severity }}</span>
              <span class="alert-msg">{{ a.message }}</span>
              <span class="alert-time">{{ fmtTime(a.triggered_at) }}</span>
            </div>
          </div>
          <div v-else class="no-alerts">无告警</div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { listDevices } from '../api/devices'
import { getDeviceCharts, getActiveAlerts } from '../api/stats'
import * as echarts from 'echarts'
import type { ECharts } from 'echarts'

const devices = ref<any[]>([])
const activeAlerts = ref<any[]>([])
const loading = ref(true)
const error = ref('')
const selectedSn = ref('')
const chartData = ref<any>(null)
const chartLoading = ref(false)

let healthChartInstance: ECharts | null = null
let qualityChartInstance: ECharts | null = null
let refreshTimer: ReturnType<typeof setInterval> | null = null

const healthChart = ref<HTMLElement | null>(null)
const qualityChart = ref<HTMLElement | null>(null)
const detailPanel = ref<HTMLElement | null>(null)

const statusCn = (s: string) => {
  const map: Record<string, string> = { online: '在线', offline: '离线', degraded: '降级', unknown: '未知' }
  return map[s] || s
}

const fmtTime = (t: string | null) => t ? new Date(t).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '无'

const load = async () => {
  try {
    const res = await listDevices()
    devices.value = res.data
  } catch (e: any) {
    error.value = '加载失败: ' + (e?.message || '未知错误')
  } finally {
    loading.value = false
  }
}

const loadAlerts = async () => {
  try {
    const res = await getActiveAlerts()
    activeAlerts.value = res.data
  } catch {}
}

const showDeviceDetail = async (sn: string) => {
  if (selectedSn.value === sn) {
    closeDetail()
    return
  }
  selectedSn.value = sn
  chartLoading.value = true
  chartData.value = null

  try {
    const res = await getDeviceCharts(sn)
    chartData.value = res.data
  } catch {
    // charts stay null
  } finally {
    chartLoading.value = false
  }
}

watch([chartData, chartLoading], async ([data, loading]) => {
  if (data && !loading) {
    await nextTick()
    await nextTick()
    renderCharts(data)
  }
}, { immediate: false })

const closeDetail = () => {
  selectedSn.value = ''
  chartData.value = null
  healthChartInstance?.dispose()
  qualityChartInstance?.dispose()
  healthChartInstance = null
  qualityChartInstance = null
}

const renderCharts = (data: any) => {
  // Health trend chart (FPS + Battery over time)
  if (healthChart.value) {
    healthChartInstance = echarts.init(healthChart.value)
    const hb = data.heartbeat_history
    if (hb.length > 0) {
      const times = hb.map((h: any) => new Date(h.time).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }))
      healthChartInstance.setOption({
        grid: { top: 10, right: 60, bottom: 30, left: 45 },
        xAxis: { type: 'category', data: times, axisLabel: { fontSize: 10 } },
        yAxis: [
          { type: 'value', name: 'FPS', min: 0, max: 35, axisLabel: { fontSize: 10 } },
          { type: 'value', name: '电量%', min: 0, max: 100, axisLabel: { fontSize: 10 } },
        ],
        tooltip: { trigger: 'axis' },
        series: [
          { type: 'line', yAxisIndex: 0, data: hb.map((h: any) => h.fps ?? 0), smooth: true, name: 'FPS', lineStyle: { color: '#2c7da0' }, itemStyle: { color: '#2c7da0' }, areaStyle: { color: 'rgba(44,125,160,0.15)' } },
          { type: 'line', yAxisIndex: 1, data: hb.map((h: any) => h.battery ?? 0), smooth: true, name: '电量%', lineStyle: { color: '#f39c12' }, itemStyle: { color: '#f39c12' } },
        ],
      })
    } else {
      healthChartInstance.setOption({
        grid: { top: 10, right: 20, bottom: 30, left: 45 },
        xAxis: { type: 'category', data: [] },
        yAxis: { type: 'value', name: 'FPS' },
        series: [{ type: 'line', data: [] }],
        graphic: { type: 'text', left: 'center', top: 'middle', style: { text: '暂无心跳数据', fill: '#999', fontSize: 14 } },
      })
    }
  }

  // Quality distribution bar chart
  if (qualityChart.value) {
    qualityChartInstance = echarts.init(qualityChart.value)
    const dist = data.quality_distribution
    qualityChartInstance.setOption({
      grid: { top: 10, right: 20, bottom: 30, left: 45 },
      xAxis: { type: 'category', data: ['正常', '掉帧', '插值', '丢失过多'], axisLabel: { fontSize: 10 } },
      yAxis: { type: 'value', name: '次数', minInterval: 1, axisLabel: { fontSize: 10 } },
      tooltip: { trigger: 'axis' },
      series: [
        {
          type: 'bar',
          data: [
            { value: dist.normal, itemStyle: { color: '#2ecc71' } },
            { value: dist.dropped_frames, itemStyle: { color: '#3498db' } },
            { value: dist.interpolated, itemStyle: { color: '#f39c12' } },
            { value: dist.loss_excessive, itemStyle: { color: '#e74c3c' } },
          ],
          barWidth: 40,
          itemStyle: { borderRadius: [6, 6, 0, 0] },
        },
      ],
    })
  }
}

onMounted(() => {
  load()
  loadAlerts()
  refreshTimer = setInterval(() => { load(); loadAlerts() }, 30000)
})

onUnmounted(() => {
  if (refreshTimer) clearInterval(refreshTimer)
  healthChartInstance?.dispose()
  qualityChartInstance?.dispose()
  window.removeEventListener('resize', handleResize)
})

const handleResize = () => {
  healthChartInstance?.resize()
  qualityChartInstance?.resize()
}

onMounted(() => {
  window.addEventListener('resize', handleResize)
})
</script>

<style scoped>
.page-title { font-size: 20px; color: #1f4e79; margin-bottom: 20px; }
.device-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }
.device-card { background: white; border-radius: 10px; padding: 20px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); cursor: pointer; transition: transform 0.15s, box-shadow 0.15s; }
.device-card:hover { transform: translateY(-2px); box-shadow: 0 4px 12px rgba(0,0,0,0.12); }
.status-online.device-card { border-left: 4px solid #27ae60; }
.status-offline.device-card { border-left: 4px solid #e74c3c; }
.status-degraded.device-card { border-left: 4px solid #f39c12; }
.device-header { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.status-dot { width: 10px; height: 10px; border-radius: 50%; }
.status-dot.online { background: #27ae60; }
.status-dot.offline { background: #e74c3c; }
.status-dot.degraded { background: #f39c12; }
.device-sn { font-weight: 600; font-size: 14px; font-family: monospace; }
.device-info { margin-bottom: 12px; }
.info-row { display: flex; justify-content: space-between; padding: 4px 0; font-size: 13px; }
.info-row .label { color: #888; }
.device-actions { display: flex; gap: 8px; align-items: center; }
.btn-sm { padding: 6px 14px; background: #eef2f6; color: #333; border: none; border-radius: 6px; text-decoration: none; font-size: 12px; }
.btn-sm:hover { background: #dde4ea; }
.expand-hint { font-size: 11px; color: #aaa; transition: color 0.2s; }
.expand-hint.active { color: #2c7da0; font-weight: 600; }
.empty { text-align: center; padding: 40px; color: #888; font-size: 16px; }
.loading { text-align: center; padding: 40px; color: #888; font-size: 16px; }
.error-msg { background: #f8d7da; color: #721c24; padding: 12px 16px; border-radius: 6px; }
.card { background: white; border-radius: 10px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); }
.detail-panel { margin-top: 16px; padding: 20px 24px; animation: slideDown 0.2s ease-out; }
@keyframes slideDown { from { opacity: 0; transform: translateY(-10px); } to { opacity: 1; transform: translateY(0); } }
.detail-header { width: 100%; }
.flex-between { display: flex; justify-content: space-between; align-items: center; }
.detail-title { font-size: 16px; color: #1f4e79; margin: 0; }
.btn-close { background: none; border: none; font-size: 28px; cursor: pointer; color: #888; line-height: 1; padding: 0 4px; }
.btn-close:hover { color: #333; }
.chart-loading { text-align: center; padding: 40px; color: #888; }
.chart-row { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 16px; }
.chart-box { min-width: 0; }
.chart-title { font-size: 13px; font-weight: 600; color: #2c7da0; margin-bottom: 8px; }
.echarts-container { width: 100%; height: 250px; }
.alerts-section { margin-top: 20px; }
.alerts-section h4 { font-size: 14px; color: #1f4e79; margin-bottom: 10px; }
.alert-item { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid #eee; font-size: 13px; }
.alert-severity { padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; text-transform: uppercase; }
.sev-warning { background: #fff3cd; color: #856404; }
.sev-critical { background: #ffe6e5; color: #bc3900; }
.alert-msg { flex: 1; }
.alert-time { color: #888; font-size: 12px; }
.no-alerts { color: #888; font-size: 13px; margin-top: 16px; text-align: center; }

/* Global alerts section */
.alerts-section {
  background: #fff5f0;
  border-radius: 16px;
  padding: 12px;
  margin-top: 24px;
  max-height: 200px;
  overflow-y: auto;
}
.alerts-title { font-weight: 700; font-size: 14px; color: #bc3900; margin-bottom: 8px; }
.alerts-list { display: flex; flex-direction: column; gap: 6px; }
.alert-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border-bottom: 1px solid #ffe0cc;
  font-size: 13px;
}
.alert-device { font-weight: 600; font-family: monospace; color: #1f4e79; min-width: 80px; }
</style>
