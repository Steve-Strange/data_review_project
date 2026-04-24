import { onMounted, onUnmounted } from 'vue'

export function useAutoRefresh(fn: () => void, intervalMs = 30000) {
  let timer: ReturnType<typeof setInterval>

  onMounted(() => {
    timer = setInterval(fn, intervalMs)
  })

  onUnmounted(() => {
    clearInterval(timer)
  })

  return { refresh: fn }
}
