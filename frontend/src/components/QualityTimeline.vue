<template>
  <div class="quality-timeline">
    <div class="timeline-header">
      <span class="camera-label">{{ cameraId }}</span>
      <span class="frame-info">{{ totalFrames }} 帧 ({{ nominalFps }} FPS)</span>
    </div>
    <div class="timeline-bar" ref="barRef" @mouseleave="hideTooltip">
      <!-- 正常背景 -->
      <div class="timeline-bg"></div>
      <!-- 异常区段 -->
      <div
        v-for="(zone, i) in segments"
        :key="i"
        class="timeline-zone"
        :class="zone.severity === 'critical' ? 'zone-critical' : 'zone-warning'"
        :style="{ left: zone.left + '%', width: zone.width + '%' }"
        @mouseenter="showTooltip($event, zone)"
        @click="$emit('jump', zone)"
      ></div>
      <!-- 悬停提示 -->
      <div v-if="tooltip.visible" class="timeline-tooltip" :style="{ left: tooltip.x + 'px', top: tooltip.y + 'px' }">
        <div class="tooltip-title">{{ tooltip.severity === 'critical' ? '严重异常' : '轻微异常' }}</div>
        <div>最大延迟: {{ tooltip.gap.toFixed(1) }}ms</div>
        <div>帧范围: {{ tooltip.startFrame }} → {{ tooltip.endFrame }}</div>
      </div>
    </div>
    <div class="timeline-legend">
      <span class="legend-item"><span class="legend-dot dot-warning"></span> 轻微异常</span>
      <span class="legend-item"><span class="legend-dot dot-critical"></span> 严重异常</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

interface Zone {
  start_frame: number
  end_frame: number
  max_gap_ms: number
  severity: 'warning' | 'critical'
}

const props = defineProps<{
  cameraId: string
  zones: Zone[]
  totalFrames: number
  nominalFps: number
}>()

defineEmits<{
  (e: 'jump', zone: Zone): void
}>()

const barRef = ref<HTMLElement | null>(null)
const tooltip = ref({ visible: false, x: 0, y: 0, severity: '', gap: 0, startFrame: 0, endFrame: 0 })

const segments = computed(() => {
  if (!props.zones || props.totalFrames === 0) return []
  return props.zones.map((z) => ({
    left: (z.start_frame / props.totalFrames) * 100,
    width: Math.max(((z.end_frame - z.start_frame) / props.totalFrames) * 100, 0.5),
    severity: z.severity,
    max_gap_ms: z.max_gap_ms,
    start_frame: z.start_frame,
    end_frame: z.end_frame,
  }))
})

function showTooltip(event: MouseEvent, zone: any) {
  const rect = barRef.value?.getBoundingClientRect()
  if (!rect) return
  tooltip.value = {
    visible: true,
    x: event.clientX - rect.left + 10,
    y: -40,
    severity: zone.severity,
    gap: zone.max_gap_ms,
    startFrame: zone.start_frame,
    endFrame: zone.end_frame,
  }
}

function hideTooltip() {
  tooltip.value.visible = false
}
</script>

<style scoped>
.quality-timeline { margin: 8px 0; }
.timeline-header { display: flex; justify-content: space-between; font-size: 12px; color: #666; margin-bottom: 4px; }
.camera-label { font-weight: 600; color: #2c7da0; }
.frame-info { font-family: monospace; }
.timeline-bar { position: relative; height: 32px; background: #e8f0e8; border-radius: 6px; overflow: hidden; cursor: pointer; }
.timeline-bg { width: 100%; height: 100%; background: linear-gradient(90deg, #d4edda 0%, #d4edda 100%); }
.timeline-zone { position: absolute; top: 0; height: 100%; opacity: 0.85; transition: opacity 0.15s; }
.timeline-zone:hover { opacity: 1; }
.zone-warning { background: #f39c12; }
.zone-critical { background: #e74c3c; }
.timeline-tooltip { position: absolute; background: #1a1a2e; color: white; padding: 6px 10px; border-radius: 6px; font-size: 11px; white-space: nowrap; z-index: 10; pointer-events: none; box-shadow: 0 2px 8px rgba(0,0,0,0.3); }
.tooltip-title { font-weight: 600; margin-bottom: 2px; }
.timeline-legend { display: flex; gap: 16px; margin-top: 4px; font-size: 11px; color: #888; }
.legend-item { display: flex; align-items: center; gap: 4px; }
.legend-dot { width: 8px; height: 8px; border-radius: 50%; }
.dot-warning { background: #f39c12; }
.dot-critical { background: #e74c3c; }
</style>
