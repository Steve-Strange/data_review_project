<template>
  <div class="audit-page">
    <div class="card">
      <div class="card-title">
        <span>&#x1F4F9; 审核任务 &amp; 视频列表</span>
        <button class="btn btn-primary" @click="createAuditTask" :disabled="creating || selectedCount === 0">
          {{ creating ? '创建中...' : '创建审核任务 (' + selectedCount + ')' }}
        </button>
      </div>

      <div class="filters-row">
        <div class="filters">
          <select v-model="filters.device_sn" @change="load" class="filter-select">
            <option value="">全部设备</option>
            <option v-for="d in devices" :key="d" :value="d">{{ d }}</option>
          </select>
          <select v-model="filters.audit_status" @change="load" class="filter-select">
            <option value="">所有状态</option>
            <option value="pending">待审核</option>
            <option value="needs_review">需复核</option>
            <option value="analyzed">已分析</option>
            <option value="reviewed">已复核</option>
          </select>
          <select v-model="filters.audit_label" @change="load" class="filter-select">
            <option value="">全部标签</option>
            <option value="normal">无掉帧</option>
            <option value="dropped_frames">有掉帧</option>
            <option value="loss_excessive">丢失过多</option>
          </select>
        </div>
        <div class="right-info">
          <span v-if="selectedCount > 0" class="selected-count">
            已选 {{ selectedCount }} 条
            <button class="btn-xs" @click="selectAllPage">全选本页</button>
            <button class="btn-xs" @click="selectFilter('pending')">全选待审核</button>
            <button class="btn-xs btn-clear" @click="clearSelection">清除</button>
          </span>
          <span class="task-progress">{{ taskProgress }}</span>
        </div>
      </div>

      <!-- 统计卡片 -->
      <div class="stats-row" v-if="stats">
        <div class="stat-card">
          <div class="stat-num">{{ stats.total_sessions }}</div>
          <div class="stat-label">总数据量</div>
        </div>
        <div class="stat-card">
          <div class="stat-num" style="color:#e67e22">{{ stats.pending_audit }}</div>
          <div class="stat-label">待审核</div>
        </div>
        <div class="stat-card">
          <div class="stat-num" style="color:#27ae60">{{ stats.normal }}</div>
          <div class="stat-label">正常</div>
        </div>
        <div class="stat-card">
          <div class="stat-num" style="color:#e74c3c">{{ stats.issues }}</div>
          <div class="stat-label">有异常</div>
        </div>
      </div>

      <!-- 数据表格 -->
      <table class="data-table" v-if="sessions.length > 0">
        <thead>
          <tr>
            <th class="col-check">
              <input type="checkbox" :checked="allSelected" @change="toggleSelectAllPage" />
            </th>
            <th>Session ID</th>
            <th>设备SN</th>
            <th>采集时间</th>
            <th>时长</th>
            <th>自动标签</th>
            <th>人工标签</th>
            <th>审核状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in sessions" :key="s.session_id" :class="{ selected: isSelected(s.session_id) }">
            <td class="col-check">
              <input type="checkbox" :checked="isSelected(s.session_id)" @change="toggleSelect(s.session_id)" />
            </td>
            <td class="mono">{{ s.session_id }}</td>
            <td>{{ s.device_sn || '-' }}</td>
            <td>{{ fmtTime(s.start_time_utc) }}</td>
            <td>{{ (s.duration_actual_s || s.duration_target_s || 0).toFixed(1) }}s</td>
            <td><quality-badge :label="s.audit_label_auto" /></td>
            <td><quality-badge :label="s.audit_label_manual" /></td>
            <td>{{ auditLabelCn(s.audit_status) }}</td>
            <td>
              <button class="btn-sm" @click="openVideoDetail(s)">审核回放</button>
            </td>
          </tr>
        </tbody>
      </table>

      <div v-if="sessions.length === 0 && !loading && !error" class="empty">暂无数据，请点击"重新扫描数据"</div>
      <div v-if="loading" class="loading">加载中...</div>
      <div v-if="error" class="error-msg">
        <p>{{ error }}</p>
        <button class="btn-sm" @click="load">重试</button>
      </div>

      <!-- 操作栏 -->
      <div class="actions-row">
        <button class="btn" @click="doScan" :disabled="scanning">{{ scanning ? '扫描中...' : '重新扫描数据' }}</button>
      </div>
    </div>

    <!-- 分页 -->
    <div class="pagination" v-if="totalPages > 1">
      <button :disabled="page <= 1" @click="goPage(page - 1)">&laquo;</button>
      <span>第 {{ page }} / {{ totalPages }} 页</span>
      <button :disabled="page >= totalPages" @click="goPage(page + 1)">&raquo;</button>
    </div>

    <!-- 视频详情模态框 -->
    <video-detail-modal
      v-if="detailModalOpen && currentSession"
      :session="currentSession"
      :cameras="currentCameras"
      @close="closeVideoDetail"
      @label-saved="onLabelSaved"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { listSessions, triggerScan } from '../api/sessions'
import { listDevices } from '../api/devices'
import { getStatsSummary } from '../api/stats'
import QualityBadge from '../components/QualityBadge.vue'
import VideoDetailModal from '../components/VideoDetailModal.vue'

const sessions = ref<any[]>([])
const devices = ref<string[]>([])
const stats = ref<any>(null)
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)
const totalPages = computed(() => Math.ceil(total.value / pageSize.value))
const loading = ref(false)
const error = ref('')
const scanning = ref(false)
const creating = ref(false)
const taskProgress = ref('')

const filters = ref({ device_sn: '', audit_status: '', audit_label: '' })

// 选择功能
const selectedSessions = ref<Set<string>>(new Set())
const selectedCount = computed(() => selectedSessions.value.size)

const isSelected = (id: string) => selectedSessions.value.has(id)
const allSelected = computed(() => sessions.value.length > 0 && sessions.value.every(s => selectedSessions.value.has(s.session_id)))

const toggleSelect = (id: string) => {
  const set = selectedSessions.value
  if (set.has(id)) set.delete(id)
  else set.add(id)
  selectedSessions.value = new Set(set)
}

const toggleSelectAllPage = () => {
  if (allSelected.value) {
    clearSelection()
  } else {
    sessions.value.forEach(s => selectedSessions.value.add(s.session_id))
    selectedSessions.value = new Set(selectedSessions.value)
  }
}

const selectAllPage = () => {
  sessions.value.forEach(s => selectedSessions.value.add(s.session_id))
  selectedSessions.value = new Set(selectedSessions.value)
}

const selectFilter = (status: string) => {
  sessions.value.filter(s => s.audit_status === status).forEach(s => selectedSessions.value.add(s.session_id))
  selectedSessions.value = new Set(selectedSessions.value)
}

const clearSelection = () => {
  selectedSessions.value = new Set()
}

// 视频详情模态框
const detailModalOpen = ref(false)
const currentSession = ref<any>(null)
const currentCameras = ref<any[]>([])

const fmtTime = (t: string | null) => {
  if (!t) return '-'
  return new Date(t).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

const auditLabelCn = (label: string | null) => {
  const map: Record<string, string> = { pending: '待审核', needs_review: '需复核', analyzing: '审核中', reviewed: '已复核', analyzed: '已分析' }
  return map[label || ''] || label || '-'
}

const openVideoDetail = async (s: any) => {
  currentSession.value = s
  currentCameras.value = []
  detailModalOpen.value = true
  try {
    const client = (await import('../api/client')).default
    const res = await client.get(`/sessions/${s.session_id}/cameras`)
    currentCameras.value = res.data.cameras || []
  } catch {}
}

const closeVideoDetail = () => {
  detailModalOpen.value = false
  currentSession.value = null
  currentCameras.value = []
}

const onLabelSaved = (label: string) => {
  if (currentSession.value) {
    currentSession.value.audit_label_manual = label
    currentSession.value.audit_status = 'reviewed'
    selectedSessions.value.delete(currentSession.value.session_id)
    selectedSessions.value = new Set(selectedSessions.value)
  }
}

const load = async () => {
  loading.value = true
  error.value = ''
  try {
    const params: Record<string, any> = { page: page.value, page_size: pageSize.value }
    if (filters.value.device_sn) params.device_sn = filters.value.device_sn
    if (filters.value.audit_status) params.audit_status = filters.value.audit_status
    if (filters.value.audit_label) params.audit_label = filters.value.audit_label
    const res = await listSessions(params)
    sessions.value = res.data.sessions
    total.value = res.data.total
    taskProgress.value = `共 ${total.value} 条记录，第 ${page.value}/${totalPages.value} 页`
  } catch (e: any) {
    error.value = '加载失败: ' + (e?.message || '未知错误')
  } finally {
    loading.value = false
  }
}

const loadStats = async () => {
  try {
    const res = await getStatsSummary()
    stats.value = res.data
  } catch {}
}

const loadDevices = async () => {
  try {
    const res = await listDevices()
    devices.value = res.data.map((d: any) => d.device_sn)
  } catch {}
}

const doScan = async () => {
  scanning.value = true
  try {
    await triggerScan()
    page.value = 1
    clearSelection()
    await Promise.all([load(), loadStats()])
  } catch (e: any) {
    alert('扫描失败: ' + (e?.message || '未知错误'))
  } finally {
    scanning.value = false
  }
}

const createAuditTask = async () => {
  if (selectedSessions.value.size === 0) {
    alert('请先勾选要审核的会话')
    return
  }
  creating.value = true
  try {
    const client = (await import('../api/client')).default
    const data: Record<string, any> = {
      session_ids: Array.from(selectedSessions.value),
    }
    await client.post('/audit/tasks', data)
    taskProgress.value = `审核任务已创建，共 ${selectedSessions.value.size} 条`
    clearSelection()
    await load()
  } catch (e: any) {
    alert('创建任务失败: ' + (e?.message || '未知错误'))
  } finally {
    creating.value = false
  }
}

const goPage = (p: number) => { page.value = p; load() }

let statsTimer: ReturnType<typeof setInterval> | null = null

onMounted(async () => {
  await Promise.all([load(), loadStats(), loadDevices()])
  statsTimer = setInterval(loadStats, 30000)
})

onUnmounted(() => {
  if (statsTimer) clearInterval(statsTimer)
})
</script>

<style scoped>
.audit-page { max-width: 1400px; }
.card {
  background: white;
  border-radius: 24px;
  box-shadow: 0 4px 12px rgba(0,0,0,0.05);
  padding: 20px 24px;
  margin-bottom: 24px;
}
.card-title {
  font-size: 20px;
  font-weight: 600;
  margin-bottom: 18px;
  border-left: 5px solid #2c7da0;
  padding-left: 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.filters-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.filters { display: flex; gap: 10px; flex-wrap: wrap; }
.filter-select { padding: 6px 12px; border: 1px solid #ddd; border-radius: 20px; font-size: 13px; background: white; }
.right-info { display: flex; align-items: center; gap: 12px; }
.selected-count { font-size: 13px; color: #2c7da0; display: flex; align-items: center; gap: 6px; }
.btn-xs {
  background: #eef2f6;
  border: none;
  padding: 3px 8px;
  border-radius: 12px;
  cursor: pointer;
  font-size: 11px;
  color: #333;
}
.btn-xs:hover { background: #dde4ea; }
.btn-xs.btn-clear { color: #e74c3c; }
.task-progress { font-size: 13px; color: #2c7da0; white-space: nowrap; }
.stats-row { display: flex; gap: 16px; margin-bottom: 20px; }
.stat-card {
  background: #f8fafc;
  border-radius: 16px;
  padding: 16px 24px;
  flex: 1;
  text-align: center;
  box-shadow: 0 1px 3px rgba(0,0,0,0.05);
}
.stat-num { font-size: 28px; font-weight: 700; }
.stat-label { font-size: 12px; color: #888; margin-top: 4px; }
.data-table { width: 100%; border-collapse: collapse; }
.data-table th { background: #f7f9fc; padding: 12px 10px; text-align: left; font-size: 13px; font-weight: 600; border-bottom: 1px solid #e9edf2; }
.data-table td { padding: 10px; border-bottom: 1px solid #e9edf2; font-size: 13px; }
.data-table tbody tr:hover { background: #f5f7fa; }
.data-table tbody tr.selected { background: #e8f4fd; }
.col-check { width: 40px; text-align: center; }
.mono { font-family: monospace; }
.actions-row { margin-top: 16px; display: flex; gap: 10px; }
.btn {
  background: #2c7da0;
  color: white;
  border: none;
  padding: 8px 16px;
  border-radius: 30px;
  cursor: pointer;
  font-weight: 500;
  font-size: 13px;
}
.btn:hover:not(:disabled) { background: #1f4e79; }
.btn:disabled { opacity: 0.6; cursor: not-allowed; }
.btn-primary { background: #2c7da0; }
.btn-primary:hover:not(:disabled) { background: #1f4e79; }
.btn-sm {
  background: #2c7da0;
  color: white;
  border: none;
  padding: 6px 14px;
  border-radius: 20px;
  cursor: pointer;
  font-size: 12px;
}
.btn-sm:hover { background: #1f4e79; }
.empty { text-align: center; padding: 40px; color: #888; font-size: 14px; }
.loading { text-align: center; padding: 40px; color: #888; font-size: 14px; }
.error-msg { background: #f8d7da; color: #721c24; padding: 12px 16px; border-radius: 6px; margin: 12px 0; display: flex; justify-content: space-between; align-items: center; }
.pagination { display: flex; justify-content: center; align-items: center; gap: 12px; margin-top: 16px; }
.pagination button { background: #eef2f6; border: none; padding: 6px 14px; border-radius: 20px; cursor: pointer; font-size: 13px; }
.pagination button:disabled { opacity: 0.4; cursor: not-allowed; }
</style>
