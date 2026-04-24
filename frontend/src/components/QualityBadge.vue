<template>
  <span v-if="label" :class="['quality-badge', 'label-' + label]">{{ labelCn(label) }}</span>
  <span v-else class="quality-badge label-unknown">未知</span>
</template>

<script setup lang="ts">
defineProps<{ label: string | null }>()

const labelCn = (l: string) => {
  const map: Record<string, string> = {
    normal: '正常',
    dropped_frames: '掉帧',
    interpolated: '插值',
    loss_excessive: '丢失过多',
    no_data: '无数据',
  }
  return map[l] || l
}
</script>

<style scoped>
.quality-badge { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 12px; font-weight: 500; }
.label-normal { background: #d4edda; color: #155724; }
.label-dropped_frames { background: #cce5ff; color: #004085; }
.label-interpolated { background: #fff3cd; color: #856404; }
.label-loss_excessive { background: #f8d7da; color: #721c24; }
.label-no_data { background: #e2e3e5; color: #383d41; }
.label-unknown { background: #f0f0f0; color: #666; }
</style>
