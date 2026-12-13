<script setup lang="ts">
import { computed } from 'vue'
import { statuses, type Glossary, type Tone } from '@/core/labels'
const props = defineProps<{
  value?: string
  terms?: Glossary
  label?: string
  tone?: Tone
  dot?: boolean
}>()
const term = computed(() => {
  const value = props.value || ''
  return props.terms?.[value] || statuses[value] || [value || '—', '']
})
</script>

<template>
  <span class="tag" :class="tone ?? term[1]">
    <span v-if="dot" class="dot" />
    {{ label || term[0] }}
  </span>
</template>
