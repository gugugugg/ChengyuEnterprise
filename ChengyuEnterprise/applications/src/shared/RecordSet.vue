<script setup lang="ts" generic="T">
import type { Ref, ComputedRef } from 'vue'
import Pager from './Pager.vue'
import AsyncState from './AsyncState.vue'

interface List<T> {
  page: Ref<number>
  size: Ref<number>
  total: ComputedRef<number>
  loading: Ref<boolean>
  error: Ref<string>
  items: ComputedRef<T[]>
  refresh: () => unknown
}
defineProps<{
  source: List<T>
  compact?: boolean
  simple?: boolean
  label?: string
  hint?: string
  scroll?: boolean
}>()
</script>

<template>
  <AsyncState
    :error="source.error.value"
    :loading="source.loading.value && !source.items.value.length"
    :empty="!source.items.value.length"
    :label="label"
    :hint="hint"
    @retry="source.refresh()"
  >
    <template v-if="$slots.empty" #empty>
      <slot name="empty" />
    </template>
    <div :key="source.page.value" class="grid-wrap" :class="{sticky:scroll}" :aria-busy="source.loading.value">
      <slot :items="source.items.value" />
    </div>
  </AsyncState>
  <Pager
    v-if="!simple && source.total.value"
    v-model="source.page.value"
    v-model:size="source.size.value"
    :total="source.total.value"
    :compact="compact"
  />
</template>
