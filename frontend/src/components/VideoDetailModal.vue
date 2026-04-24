<template>
  <div class="modal-overlay" @click.self="close">
    <div class="modal-content">
      <div class="modal-header">
        <h3>视频详情 & 人工复核</h3>
        <div class="header-actions">
          <select v-model="selectedCamera" class="camera-select">
            <option value="">所有相机</option>
            <option v-for="c in cameraNames" :key="c" :value="c">{{ c }}</option>
          </select>
          <button class="btn-close" @click="close">关闭</button>
        </div>
      </div>

      <!-- 会话信息 -->
      <div class="session-info">
        <span class="info-item">设备: <strong>{{ session.device_sn || '-' }}</strong></span>
        <span class="info-item">时间: <strong>{{ fmtTime(session.start_time_utc) }}</strong></span>
        <span class="info-item">时长: <strong>{{ (session.duration_actual_s || session.duration_target_s || 0).toFixed(1) }}s</strong></span>
        <span class="info-item">当前标签: <quality-badge :label="session.audit_label_manual || session.audit_label_auto" /></span>
      </div>

      <!-- 视频回放区 -->
      <div class="video-section" v-if="videos.length > 0">
        <h4>视频回放</h4>
        <div class="video-grid">
          <div v-for="v in filteredVideos" :key="v.relative_path" class="video-player-box">
            <div class="video-label">{{ v.camera }} — {{ v.device }} ({{ formatSize(v.size_bytes) }})</div>
            <video
              v-if="canPlay(v.relative_path)"
              :src="videoSrc(v.relative_path)"
              controls
              preload="metadata"
              class="video-player"
            ></video>
            <div v-else class="video-fallback">
              <p>格式不支持 ({{ v.relative_path.split('.').pop() }})</p>
              <p>文件大小: {{ formatSize(v.size_bytes) }}</p>
              <a :href="videoSrc(v.relative_path)" download class="download-link">下载查看</a>
            </div>
          </div>
        </div>
      </div>

      <!-- 帧间隔时间可视化 -->
      <div class="charts-section" v-if="frameGapsLoaded">
        <h4>帧间隔时间分析</h4>
        <frame-gap-chart
          v-for="camId in gapChartCameraNames"
          :key="camId"
          :camera-id="camId"
          :gaps="frameGapData[camId]?.gaps || []"
          :nominal-gap-ms="frameGapData[camId]?.nominal_gap_ms || 30"
          :total-frames="frameGapData[camId]?.frame_count || 0"
        />
      </div>
      <div v-else-if="loadingGaps" class="loading-charts">加载中...</div>

      <!-- 相机质量表 -->
      <div class="camera-quality-section" v-if="cameras.length > 0">
        <h4>相机质量分析</h4>
        <table class="quality-table">
          <thead>
            <tr>
              <th>相机</th>
              <th>预期帧</th>
              <th>实际帧</th>
              <th>帧比</th>
              <th>平均帧距</th>
              <th>最大帧距</th>
              <th>大间隙数</th>
              <th>质量标签</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in filteredCameras" :key="c.camera_id">
              <td class="cam-name">{{ c.camera_id }}</td>
              <td>{{ c.expected_frames || 0 }}</td>
              <td>{{ c.actual_frames || 0 }}</td>
              <td :class="ratioClass(c.frame_ratio)">{{ (c.frame_ratio || 0).toFixed(3) }}</td>
              <td>{{ c.mean_gap_ms ? c.mean_gap_ms.toFixed(1) + 'ms' : '-' }}</td>
              <td>{{ c.max_gap_ms ? c.max_gap_ms.toFixed(1) + 'ms' : '-' }}</td>
              <td>{{ c.large_gap_count || 0 }}</td>
              <td><quality-badge :label="c.quality_label" /></td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 修正按钮 -->
      <div class="mark-toolbar">
        <button class="btn-mark btn-normal" @click="markAs('normal')">✅ 修正为无掉帧</button>
        <button class="btn-mark btn-interpolated" @click="markAs('interpolated')">🔁 修正为有插值</button>
        <button class="btn-mark btn-loss" @click="markAs('loss_excessive')">⚠️ 修正为丢失过多</button>
        <button class="btn-mark btn-dropped" @click="markAs('dropped_frames')">📉 修正为有掉帧</button>
      </div>

      <p class="help-text">视频可播放时可通过时间轴查看原始帧数据，帧间隔图表中绿色=正常、橙色=警告、红色=严重异常</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { getFrameGaps, getSessionVideos, videoUrl } from '../api/sessions'
import QualityBadge from './QualityBadge.vue'
import FrameGapChart from './FrameGapChart.vue'

const props = defineProps<{
  session: any
  cameras: any[]
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'label-saved', label: string): void
}>()

const fmtTime = (t: string | null) => t ? new Date(t).toLocaleString('zh-CN') : '-'

const ratioClass = (r: number) => {
  if (!r) return 'ratio-bad'
  if (r >= 0.9 && r <= 1.1) return 'ratio-good'
  if (r >= 0.5) return 'ratio-warn'
  return 'ratio-bad'
}

const close = () => emit('close')

const markAs = async (label: string) => {
  try {
    const client = (await import('../api/client')).default
    await client.put(`/sessions/${props.session.session_id}/audit-label`, { label })
    emit('label-saved', label)
    close()
  } catch (e: any) {
    alert('保存失败: ' + (e?.message || '未知错误'))
  }
}

// Video data
const videos = ref<any[]>([])
const selectedCamera = ref('')
const frameGapData = ref<Record<string, any>>({})
const frameGapsLoaded = ref(false)
const loadingGaps = ref(false)

const cameraNames = computed(() => {
  const names = new Set<string>()
  props.cameras.forEach(c => names.add(c.camera_id))
  Object.keys(frameGapData.value).forEach(k => names.add(k))
  return Array.from(names).sort()
})

// Only cameras with actual frame gap data
const gapChartCameraNames = computed(() => {
  return Object.keys(frameGapData.value).sort()
})

const filteredCameras = computed(() => {
  if (!selectedCamera.value) return props.cameras
  return props.cameras.filter(c => c.camera_id === selectedCamera.value)
})

const filteredCameraNames = computed(() => {
  if (!selectedCamera.value) return cameraNames.value
  return cameraNames.value.filter(n => n === selectedCamera.value)
})

const filteredVideos = computed(() => {
  let vids = videos.value
  // Exclude raw depth files, keep only heatmap variants
  vids = vids.filter(v => !v.relative_path.includes('depth') || v.is_heatmap)
  if (!selectedCamera.value) return vids
  return vids.filter(v => v.camera === selectedCamera.value || v.device === selectedCamera.value)
})

const videoSrc = (relativePath: string) => {
  // For non-heatmap MKV files, append .transcoded so backend serves MP4
  const ext = relativePath.split('.').pop()?.toLowerCase()
  if (ext === 'mkv' && !relativePath.includes('.heatmap')) {
    relativePath = relativePath + '.transcoded'
  }
  return videoUrl(props.session.session_id, relativePath)
}

const formatSize = (bytes: number) => {
  if (bytes > 1e9) return (bytes / 1e9).toFixed(1) + ' GB'
  if (bytes > 1e6) return (bytes / 1e6).toFixed(0) + ' MB'
  return (bytes / 1e3).toFixed(0) + ' KB'
}

const canPlay = (path: string) => {
  const ext = path.split('.').pop()?.toLowerCase()
  return ext === 'mp4' || ext === 'webm' || ext === 'mjpg' || ext === 'heatmap' || ext === 'mkv'
}

async function loadData() {
  loadingGaps.value = true
  try {
    const [gapsRes, videosRes] = await Promise.all([
      getFrameGaps(props.session.session_id),
      getSessionVideos(props.session.session_id),
    ])
    frameGapData.value = gapsRes.data
    frameGapsLoaded.value = true
    videos.value = videosRes.data.videos || []
  } catch (e: any) {
    console.error('Failed to load frame gaps:', e)
  } finally {
    loadingGaps.value = false
  }
}

watch(() => props.session.session_id, loadData, { immediate: true })
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0,0,0,0.8);
  z-index: 1000;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 20px;
  overflow-y: auto;
}
.modal-content {
  background: white;
  border-radius: 24px;
  max-width: 1400px;
  width: 100%;
  padding: 24px;
  margin-top: 20px;
  margin-bottom: 20px;
  animation: fadeIn 0.2s ease-out;
}
@keyframes fadeIn { from { opacity: 0; transform: scale(0.97); } to { opacity: 1; transform: scale(1); } }
.modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.modal-header h3 { font-size: 18px; color: #1f4e79; }
.header-actions { display: flex; gap: 10px; align-items: center; }
.camera-select { padding: 6px 12px; border: 1px solid #ddd; border-radius: 8px; font-size: 13px; background: white; }
.btn-close { background: #ccc; border: none; padding: 6px 14px; border-radius: 20px; cursor: pointer; font-size: 13px; }
.btn-close:hover { background: #aaa; }
.session-info {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
  padding: 10px 14px;
  background: #f8fafc;
  border-radius: 12px;
  font-size: 13px;
}
.info-item { display: flex; align-items: center; gap: 4px; }

/* Video section */
.video-section { margin-bottom: 16px; }
.video-section h4 { font-size: 14px; color: #2c7da0; margin-bottom: 10px; border-left: 3px solid #2c7da0; padding-left: 8px; }
.video-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(480px, 1fr)); gap: 16px; }
.video-player-box { background: #0a1c2a; border-radius: 12px; overflow: hidden; }
.video-label { padding: 8px 12px; background: #1e2f3d; color: white; font-size: 13px; }
.video-player { width: 100%; max-height: 400px; background: #000; display: block; }
.video-fallback { padding: 40px 20px; text-align: center; color: #667; }
.video-fallback p { margin: 4px 0; }
.download-link { color: #2c7da0; text-decoration: underline; font-size: 13px; }

/* Charts section */
.charts-section { margin-bottom: 16px; }
.charts-section h4 { font-size: 14px; color: #2c7da0; margin-bottom: 10px; border-left: 3px solid #2c7da0; padding-left: 8px; }
.loading-charts { text-align: center; padding: 20px; color: #888; }

/* Camera quality section */
.camera-quality-section { margin-bottom: 16px; }
.camera-quality-section h4 { font-size: 14px; color: #2c7da0; margin-bottom: 10px; border-left: 3px solid #2c7da0; padding-left: 8px; }
.quality-table { width: 100%; border-collapse: collapse; }
.quality-table th { background: #eef2f6; padding: 8px 10px; text-align: left; font-size: 12px; font-weight: 600; }
.quality-table td { padding: 6px 10px; border-top: 1px solid #eee; font-size: 13px; }
.cam-name { font-weight: 600; color: #2c7da0; }
.ratio-good { color: #27ae60; font-weight: 600; }
.ratio-warn { color: #f39c12; font-weight: 600; }
.ratio-bad { color: #e74c3c; font-weight: 600; }

.mark-toolbar { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.btn-mark { padding: 8px 16px; border: none; border-radius: 20px; color: white; cursor: pointer; font-size: 13px; font-weight: 500; }
.btn-normal { background: #2ecc71; }
.btn-normal:hover { background: #27ae60; }
.btn-interpolated { background: #f39c12; }
.btn-interpolated:hover { background: #e67e22; }
.btn-loss { background: #e74c3c; }
.btn-loss:hover { background: #c0392b; }
.btn-dropped { background: #3498db; }
.btn-dropped:hover { background: #2980b9; }
.help-text { font-size: 12px; color: #888; margin-top: 4px; }
</style>
