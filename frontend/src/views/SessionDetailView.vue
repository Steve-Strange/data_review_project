<template>
  <div>
    <router-link to="/sessions" class="back-link">&larr; 返回列表</router-link>

    <div v-if="loading" class="loading">加载中...</div>

    <div v-else-if="error" class="error-msg">
      <p>{{ error }}</p>
      <button class="btn btn-sm" @click="loadData">重试</button>
    </div>

    <template v-else-if="session">
      <div class="detail-header">
        <div>
          <h2>{{ session.session_id }}</h2>
          <p class="meta">
            设备: {{ session.device_sn || '-' }} |
            时间: {{ fmtTime(session.start_time_utc) }} |
            时长: {{ (session.duration_actual_s || session.duration_target_s || 0).toFixed(1) }}s |
            状态: <span :class="['badge', statusClass(session.status)]">{{ session.status || 'unknown' }}</span>
          </p>
        </div>
        <quality-badge :label="session.audit_label_auto || session.audit_label_manual" />
      </div>

      <div class="section">
        <h3>审核信息</h3>
        <div class="info-grid">
          <div class="info-item"><label>自动标签</label><quality-badge :label="session.audit_label_auto" /></div>
          <div class="info-item"><label>人工标签</label><quality-badge :label="session.audit_label_manual" /></div>
          <div class="info-item"><label>审核状态</label><span>{{ auditLabelCn(session.audit_status) }}</span></div>
          <div class="info-item"><label>有PNG帧</label><span>{{ session.has_png_frames ? '是' : '否' }}</span></div>
          <div class="info-item"><label>有原始视频</label><span>{{ session.has_raw_video ? '是' : '否' }}</span></div>
          <div class="info-item"><label>相机数</label><span>{{ session.camera_count }}</span></div>
        </div>
      </div>

      <div class="section" v-if="cameras.length > 0">
        <h3>相机质量分析</h3>
        <table class="data-table">
          <thead>
            <tr><th>相机</th><th>预期帧</th><th>实际帧</th><th>帧比</th><th>质量标签</th><th>异常区段</th></tr>
          </thead>
          <tbody>
            <tr v-for="c in cameras" :key="c.camera_id">
              <td>{{ c.camera_id }}</td>
              <td>{{ c.expected_frames || '-' }}</td>
              <td>{{ c.actual_frames || '-' }}</td>
              <td>{{ c.frame_ratio ? c.frame_ratio.toFixed(3) : '-' }}</td>
              <td><quality-badge :label="c.quality_label" /></td>
              <td>{{ c.anomaly_zones ? c.anomaly_zones.length : 0 }}</td>
            </tr>
          </tbody>
        </table>

        <!-- 时间轴可视化 -->
        <div class="timeline-section">
          <h4>帧时间轴异常分布</h4>
          <div v-for="c in cameras" :key="'tl-' + c.camera_id" class="timeline-row">
            <quality-timeline
              :camera-id="c.camera_id"
              :zones="c.anomaly_zones || []"
              :total-frames="c.expected_frames || 0"
              :nominal-fps="c.nominal_fps || 30"
              @jump="jumpToFrame"
            />
          </div>
        </div>
      </div>

      <div class="section" v-if="frameSummaryKeys.length > 0">
        <h3>帧统计</h3>
        <div class="info-grid">
          <div class="info-item" v-for="cam in frameSummaryKeys" :key="cam">
            <label>{{ cam }}</label><span>{{ session.frame_summary[cam] }} 帧</span>
          </div>
        </div>
      </div>

      <div class="section">
        <h3>人工修正</h3>
        <div class="label-buttons">
          <button class="btn-label" :class="{ active: currentLabel === 'normal' }" @click="setLabel('normal')">正常（无掉帧）</button>
          <button class="btn-label" :class="{ active: currentLabel === 'interpolated' }" @click="setLabel('interpolated')">有插值</button>
          <button class="btn-label" :class="{ active: currentLabel === 'loss_excessive' }" @click="setLabel('loss_excessive')">丢失过多</button>
          <button class="btn-label" :class="{ active: currentLabel === 'dropped_frames' }" @click="setLabel('dropped_frames')">有掉帧</button>
        </div>
        <textarea v-model="notes" placeholder="备注（可选）..." class="notes-input"></textarea>
        <button class="btn btn-primary" @click="saveLabel" :disabled="!currentLabel || saving">{{ saving ? '保存中...' : '保存标签' }}</button>
      </div>

      <!-- 视频回放区 (暂未启用) -->
      <div class="section section-video">
        <h3>视频回放 <span class="badge-video">暂未启用</span></h3>
        <p class="video-placeholder-text">
          待后端接入 HLS 视频流后，此处将展示双路视频回放（鱼眼镜头 + 第一视角RGB）及时间轴跳转功能。
        </p>
        <div class="video-placeholder-boxes">
          <div class="video-placeholder">
            <div class="video-placeholder-label">鱼眼镜头 (矫正后)</div>
            <div class="video-placeholder-content">等待视频流接入</div>
          </div>
          <div class="video-placeholder">
            <div class="video-placeholder-label">第一视角 RGB</div>
            <div class="video-placeholder-content">等待视频流接入</div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getSession, getSessionCameras, setManualLabel } from '../api/sessions'
import QualityBadge from '../components/QualityBadge.vue'
import QualityTimeline from '../components/QualityTimeline.vue'

const route = useRoute()
const session = ref<any>(null)
const cameras = ref<any[]>([])
const notes = ref('')
const currentLabel = ref('')
const loading = ref(true)
const error = ref('')
const saving = ref(false)

const frameSummaryKeys = computed(() => {
  if (!session.value?.frame_summary) return []
  return Object.keys(session.value.frame_summary)
})

const fmtTime = (t: string | null) => t ? new Date(t).toLocaleString('zh-CN') : '-'

const auditLabelCn = (label: string | null) => {
  const map: Record<string, string> = { pending: '待审核', needs_review: '需复核', analyzed: '已分析', reviewed: '已复核' }
  return map[label || ''] || label || '-'
}

const statusClass = (status: string | null) => {
  if (status === 'completed') return 'badge-completed'
  if (status === 'error') return 'badge-error'
  return ''
}

const setLabel = (label: string) => { currentLabel.value = label }

const saveLabel = async () => {
  if (!currentLabel.value || !session.value) return
  saving.value = true
  try {
    await setManualLabel(session.value.session_id, currentLabel.value, notes.value || undefined)
    session.value.audit_label_manual = currentLabel.value
    session.value.audit_status = 'reviewed'
  } catch (e: any) {
    alert('保存失败: ' + (e?.message || '未知错误'))
  } finally {
    saving.value = false
  }
}

const jumpToFrame = (zone: any) => {
  console.log('Jump to frame:', zone)
  // Future: seek video player to zone.start_frame / fps
}

const loadData = async () => {
  const id = route.params.id as string
  loading.value = true
  error.value = ''
  try {
    const [s, c] = await Promise.all([
      getSession(id),
      getSessionCameras(id).catch(() => ({ data: { cameras: [] } })),
    ])
    session.value = s.data
    cameras.value = c.data.cameras || []
  } catch (e: any) {
    error.value = '加载失败: ' + (e?.message || '未知错误')
  } finally {
    loading.value = false
  }
}

onMounted(loadData)
</script>

<style scoped>
.back-link { display: inline-block; margin-bottom: 16px; color: #2c7da0; text-decoration: none; font-size: 14px; }
.back-link:hover { text-decoration: underline; }
.detail-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 20px; }
.detail-header h2 { font-size: 18px; color: #1f4e79; }
.meta { font-size: 13px; color: #666; margin-top: 4px; }
.section { background: white; border-radius: 8px; padding: 16px 20px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
.section h3 { font-size: 15px; color: #2c7da0; margin-bottom: 12px; border-left: 3px solid #2c7da0; padding-left: 10px; }
.info-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }
.info-item { display: flex; flex-direction: column; }
.info-item label { font-size: 11px; color: #888; margin-bottom: 2px; }
.data-table { width: 100%; border-collapse: collapse; }
.data-table th { background: #eef2f6; padding: 8px 10px; text-align: left; font-size: 12px; }
.data-table td { padding: 6px 10px; border-top: 1px solid #eee; font-size: 13px; }
.label-buttons { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
.btn-label { padding: 8px 16px; border: 2px solid #ddd; border-radius: 6px; background: white; cursor: pointer; font-size: 13px; }
.btn-label:hover { border-color: #2c7da0; }
.btn-label.active { border-color: #2c7da0; background: #eef2f6; }
.notes-input { width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 6px; resize: vertical; min-height: 60px; margin-bottom: 8px; }
.btn { padding: 8px 20px; border: none; border-radius: 6px; cursor: pointer; font-size: 13px; }
.btn-sm { background: #eef2f6; color: #333; font-size: 12px; padding: 6px 12px; }
.btn:disabled { opacity: 0.6; cursor: not-allowed; }
.btn-primary { background: #2c7da0; color: white; }
.btn-primary:hover:not(:disabled) { background: #1f4e79; }
.badge { padding: 2px 8px; border-radius: 10px; font-size: 11px; }
.badge-completed { background: #d4edda; color: #155724; }
.badge-error { background: #f8d7da; color: #721c24; }
.loading { text-align: center; padding: 40px; font-size: 16px; color: #888; }
.error-msg { background: #f8d7da; color: #721c24; padding: 12px 16px; border-radius: 6px; margin: 16px 0; display: flex; justify-content: space-between; align-items: center; }

/* Timeline section */
.timeline-section { margin-top: 16px; padding-top: 12px; border-top: 1px solid #eee; }
.timeline-section h4 { font-size: 13px; color: #2c7da0; margin-bottom: 10px; }
.timeline-row { margin-bottom: 10px; }

/* Video placeholder */
.section-video { border: 1px dashed #ddd; }
.badge-video { font-size: 11px; background: #e2e3e5; color: #383d41; padding: 2px 8px; border-radius: 10px; vertical-align: middle; }
.video-placeholder-text { font-size: 13px; color: #666; margin-bottom: 12px; }
.video-placeholder-boxes { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.video-placeholder { background: #0a1c2a; border-radius: 12px; overflow: hidden; min-height: 200px; display: flex; flex-direction: column; }
.video-placeholder-label { padding: 8px 12px; background: #1e2f3d; color: white; font-size: 13px; }
.video-placeholder-content { flex: 1; display: flex; align-items: center; justify-content: center; color: #667; font-size: 14px; }
</style>
