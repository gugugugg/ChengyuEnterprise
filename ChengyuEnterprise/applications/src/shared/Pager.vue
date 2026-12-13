<script setup lang="ts">
import { computed } from 'vue'
import { ChevronLeft, ChevronRight, MoreHorizontal } from 'lucide-vue-next'
import { numeric } from '@/core/format'

const current = defineModel<number>({required: true})
const size = defineModel<number>('size', {required: true})
const props = defineProps<{ total: number; compact?: boolean; unit?: string; options?: number[] }>()
const pages = computed(() => Math.max(1, Math.ceil(props.total / size.value)))
const choices = computed(() => {
  const variants = new Set([size.value, ...(props.options || [20, 40, 80])])
  return Array.from(variants).sort((a,b) => a-b)
})
const indexes = computed(() => {
  const values: (string | number)[] = []
  if (pages.value <= 7) return Array.from({length: pages.value}, (_, index) => index + 1)
  values.push(1)
  const first = Math.max(2, Math.min(current.value - 1, pages.value - 3))
  if (first > 2) values.push('before')
  for (let n = first; n <= first + 2; n++) values.push(n)
  if (first + 2 < pages.value - 1) values.push('after')
  values.push(pages.value)
  return values
})
const firstRow = computed(() => props.total ? (current.value - 1) * size.value + 1 : 0)
const lastRow = computed(() => Math.min(props.total, current.value * size.value))
</script>

<template>
  <div class="pager" :class="{compact}">
    <span class="record-count">
      <span v-if="total && !compact" class="range">{{ numeric(firstRow) }}–{{ numeric(lastRow) }} / </span>
      共 {{ numeric(total) }} {{ unit || '条' }}
    </span>
    <select v-if="!compact && total > choices[0]" v-model="size" aria-label="每页数量">
      <option v-for="n in choices" :key="n" :value="n">{{ n }} 条／页</option>
    </select>
    <nav v-if="pages > 1" aria-label="页码">
      <button type="button" class="page-button" :disabled="current <= 1" aria-label="上一页" @click="current--">
        <ChevronLeft :size="16" />
      </button>
      <template v-if="!compact">
        <template v-for="n in indexes" :key="n">
          <button
            v-if="typeof n === 'number'"
            type="button"
            class="page-button index"
            :aria-current="current === n ? 'page' : undefined"
            @click="current = n"
          >
            {{ n }}
          </button>
          <MoreHorizontal v-else class="index gap" :size="14" />
        </template>
      </template>
      <span class="current">{{ current }} / {{ numeric(pages) }}</span>
      <button type="button" class="page-button" :disabled="current >= pages" aria-label="下一页" @click="current++">
        <ChevronRight :size="16" />
      </button>
    </nav>
  </div>
</template>

<style scoped>
.pager {
  display: flex;
  align-items: center;
  padding: 13px var(--space);
  min-height: 55px;
  gap: 14px;
  flex-wrap: wrap;
  border-top: 1px solid var(--rule);
  color: var(--quiet);
  font-size: 13px;
}
.record-count {
  margin-right: auto;
  white-space: nowrap;
}
nav {
  display: flex;
  gap: 3px;
  align-items: center;
}
select {
  min-height: 31px;
  height: 31px;
  padding: 3px 8px;
  font-size: 13px;
}
.page-button {
  padding: 0 7px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--text);
  min-width: 30px;
  height: 30px;
  font-size: 13px;
}
.page-button:hover:enabled {
  background: var(--hover);
}
.page-button[aria-current=page] {
  color: var(--port);
  font-weight: 650;
  background: var(--foam);
}
.gap { margin-inline: 4px }
.current { display: none }
.compact { padding: 9px 3px; min-height: 44px }
.compact .current { display: block; margin-inline: 5px }
@media (max-width: 760px) {
  .index,.range,select { display: none }
  .current { display: block; margin-inline: 5px }
}
</style>
