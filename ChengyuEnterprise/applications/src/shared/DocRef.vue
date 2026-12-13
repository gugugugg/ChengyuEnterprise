<script setup lang="ts">
import { Copy } from 'lucide-vue-next'
import { copyText } from '@/core/clipboard'
defineProps<{code?: string | null; label?: string; link?: boolean}>()
defineEmits<{open: []}>()
</script>

<template>
  <span v-if="code" class="doc-ref">
    <button v-if="link" class="btn-link code" type="button" @click="$emit('open')">
      {{ code }}
    </button>
    <span v-else class="code">{{ code }}</span>
    <button
      type="button"
      class="copy"
      :title="'复制'+(label||'单号')"
      :aria-label="'复制'+(label||'单号')"
      @click.stop="copyText(code, label)"
    >
      <Copy :size="13" />
    </button>
  </span>
  <span v-else class="subtle">—</span>
</template>

<style scoped>
.doc-ref {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  white-space: nowrap;
}
.copy {
  height: 22px;
  padding-inline: 3px;
  display: inline-flex;
  align-items: center;
  align-self: center;
  color: #6c828b;
}
.copy:hover { color: var(--sea); background: var(--foam) }
</style>
