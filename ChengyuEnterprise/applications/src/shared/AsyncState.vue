<script setup lang="ts">
import { LoaderCircle, PackageOpen, CircleAlert } from 'lucide-vue-next'
defineProps<{loading?: boolean; error?: string; empty?: boolean; label?: string; hint?: string; inline?: boolean}>()
defineEmits<{retry: []}>()
</script>

<template>
  <div v-if="error" role="alert" class="empty-state" :class="{short:inline}">
    <CircleAlert :size="26" />
    <p>{{ error }}</p>
    <button type="button" class="btn btn-small" @click="$emit('retry')">重新加载</button>
  </div>
  <div v-else-if="loading" class="empty-state" role="status" :class="{short:inline}">
    <LoaderCircle :size="24" class="busy" />
    <span>正在读取</span>
  </div>
  <div v-else-if="empty" class="empty-state" :class="{short:inline}">
    <slot name="empty">
      <PackageOpen :size="32" />
      <p>{{ label || '暂无符合条件的记录' }}</p>
      <small v-if="hint">{{ hint }}</small>
    </slot>
  </div>
  <slot v-else />
</template>

<style scoped>
.empty-state.short {
  min-height: 82px;
  padding-block: 14px;
  flex-direction: row;
  flex-wrap: wrap;
}
</style>
