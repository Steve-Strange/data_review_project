<template>
  <div>
    <h2 class="page-title">审核结果</h2>

    <div v-if="loading && tasks.length === 0" class="loading">加载中...</div>
    <div v-if="error" class="error-msg">{{ error }}</div>

    <!-- 任务列表 -->
    <div class="task-list" v-if="tasks.length > 0">
      <div class="task-card" v-for="t in tasks" :key="t.id">
        <div class="task-header">
          <div class="task-id">任务 #{{ t.id }}</div>
          <span class="task-status" :class="'status-' + t.status">{{ statusCn(t.status) }}</span>
        </div>
        <div class="task-meta">
          <div class="meta-row">
            <span class="label">创建时间</span>
            <span>{{ fmtTime(t.created_at) }}</span>
          </div>
          <div class="meta-row">
            <span class="label">总会话数</span>
            <span>{{ t.total_sessions }}</span>
          </div>
          <div class="meta-row">
            <span class="label">完成数</span>
            <span>{{ t.completed_sessions }}</span>
          </div>
          <div class="meta-row">
            <span class="label">失败数</span>
            <span>{{ t.failed_sessions }}</span>
          </div>
          <div class="meta-row" v-if="t.filter_device_sn">
            <span class="label">筛选设备</span>
            <span class="mono">{{ t.filter_device_sn }}</span>
          </div>
        </div>
        <!-- 进度条 -->
        <div class="progress-bar" v-if="t.total_sessions > 0 && t.status === 'running'">
          <div class="progress-fill" :style="{ width: progressPercent(t) + '%' }"></div>
          <span class="progress-text">{{ progressPercent(t) }}%</span>
        </div>
        <!-- 结果摘要 -->
        <div class="task-result" v-if="t.status === 'completed' && t.total_sessions > 0">
          <div class="result-label">审核完成: {{ t.completed_sessions }}/{{ t.total_sessions }} 条</div>
          <div class="result-actions">
            <router-link :to="{ path: '/sessions', query: { audit_status: 'needs_review' } }" class="btn-sm">查看需复核会话</router-link>
          </div>
        </div>
        <div class="task-error" v-if="t.failed_sessions > 0">
          ⚠️ {{ t.failed_sessions }} 条会话审核失败
        </div>
      </div>
    </div>

    <div v-if="tasks.length === 0 && !loading && !error" class="empty">
      暂无审核任务，请在视频审核页点击"创建审核任务"
    </div>

    <button class="btn-refresh" @click="load" :disabled="refreshing">
      {{ refreshing ? '刷新中...' : '🔄 刷新任务状态' }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { listAuditTasks } from '../api/audit'

const tasks = ref<any[]>([])
const loading = ref(true)
const error = ref('')
const refreshing = ref(false)

const statusCn = (s: string) => {
  const map: Record<string, string> = { pending: '等待中', running: '运行中', completed: '已完成', failed: '失败' }
  return map[s] || s
}

const fmtTime = (t: string | null) => t ? new Date(t).toLocaleString('zh-CN') : '-'

const progressPercent = (t: any) => {
  if (t.total_sessions === 0) return 0
  return Math.round(((t.completed_sessions + t.failed_sessions) / t.total_sessions) * 100)
}

const load = async () => {
  refreshing.value = true
  try {
    const res = await listAuditTasks()
    tasks.value = res.data
  } catch (e: any) {
    error.value = '加载失败: ' + (e?.message || '未知错误')
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

let timer: ReturnType<typeof setInterval> | null = null

onMounted(() => {
  load()
  timer = setInterval(load, 15000)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<style scoped>
.page-title { font-size: 20px; color: #1f4e79; margin-bottom: 20px; }
.loading { text-align: center; padding: 40px; color: #888; font-size: 16px; }
.error-msg { background: #f8d7da; color: #721c24; padding: 12px 16px; border-radius: 6px; }
.task-list { display: grid; gap: 16px; }
.task-card {
  background: white;
  border-radius: 16px;
  padding: 20px 24px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.06);
  border-left: 5px solid #ddd;
}
.task-card:has(.status-completed) { border-left-color: #2ecc71; }
.task-card:has(.status-running) { border-left-color: #3498db; }
.task-card:has(.status-failed) { border-left-color: #e74c3c; }
.task-card:has(.status-pending) { border-left-color: #f39c12; }
.task-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.task-id { font-size: 16px; font-weight: 600; color: #1f4e79; }
.task-status { padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: 500; }
.status-pending { background: #fff3cd; color: #856404; }
.status-running { background: #cce5ff; color: #004085; }
.status-completed { background: #d4edda; color: #155724; }
.status-failed { background: #f8d7da; color: #721c24; }
.task-meta { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 8px; }
.meta-row { display: flex; justify-content: space-between; font-size: 13px; }
.meta-row .label { color: #888; }
.mono { font-family: monospace; }
.progress-bar { position: relative; height: 24px; background: #e9edf2; border-radius: 12px; margin-top: 12px; overflow: hidden; }
.progress-fill { height: 100%; background: linear-gradient(90deg, #3498db, #2ecc71); border-radius: 12px; transition: width 0.3s; }
.progress-text { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); font-size: 12px; font-weight: 600; color: #333; }
.task-result { margin-top: 12px; padding: 10px 14px; background: #f8fafc; border-radius: 10px; display: flex; justify-content: space-between; align-items: center; }
.result-label { font-size: 13px; color: #2c7da0; }
.result-actions { display: flex; gap: 8px; }
.btn-sm {
  background: #2c7da0;
  color: white;
  border: none;
  padding: 6px 14px;
  border-radius: 20px;
  cursor: pointer;
  font-size: 12px;
  text-decoration: none;
}
.btn-sm:hover { background: #1f4e79; }
.task-error { margin-top: 10px; padding: 8px 12px; background: #fff3cd; color: #856404; border-radius: 8px; font-size: 13px; }
.empty { text-align: center; padding: 40px; color: #888; font-size: 14px; }
.btn-refresh {
  display: block;
  margin: 20px auto 0;
  background: #eef2f6;
  color: #333;
  border: none;
  padding: 10px 20px;
  border-radius: 20px;
  cursor: pointer;
  font-size: 13px;
}
.btn-refresh:hover:not(:disabled) { background: #dde4ea; }
.btn-refresh:disabled { opacity: 0.6; cursor: not-allowed; }
</style>
