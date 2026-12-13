<script setup lang="ts" generic="T">
import { Download, X } from 'lucide-vue-next'
import { usePagedExport, type ColumnSpec } from '@/core/export'
import { type Query } from '@/core/rpc'
defineProps<{
  path: string
  query: Query
  file: string
  columns: ColumnSpec<T>[]
  label?: string
  disabled?: boolean
}>()
const { running, count, exportAll, cancel } = usePagedExport<T>()
</script>

<template>
  <button v-if="running" type="button" class="btn" @click="cancel">
    <X :size="16" />中止导出 · {{ count }}
  </button>
  <button v-else class="btn" type="button" :disabled="disabled" @click="exportAll(path,query,file,columns)">
    <Download :size="16" />{{ label || '导出' }}
  </button>
</template>
