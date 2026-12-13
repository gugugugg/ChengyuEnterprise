<script setup lang="ts">
import { computed } from 'vue'
import { shiftDays, weekStart } from '@/core/format'
import { today } from '@/core/station'

const start = defineModel<string>('from', {required: true})
const end = defineModel<string>('to', {required: true})
const props = defineProps<{base?: string; presets?: boolean; clearable?: boolean}>()
const day = computed(() => props.base || today.value)
const ranges = computed(() => [
  {name: '当日', start: day.value},
  {name: '本周', start: weekStart(day.value)},
  {name: '近7天', start: shiftDays(day.value, -6)},
  {name: '近30天', start: shiftDays(day.value, -29)},
  {name: '本月', start: day.value.slice(0,7) + '-01'},
])
function change(from = '', to = day.value) {
  start.value = from
  end.value = to
}
</script>

<template>
  <div class="date-range">
    <div v-if="presets" class="segments">
      <button
        v-for="range in ranges" :key="range.name"
        type="button"
        :aria-pressed="start === range.start && end === day"
        @click="change(range.start)"
      >
        {{ range.name }}
      </button>
    </div>
    <div class="row-tight">
      <input v-model="start" type="date" aria-label="开始日期" :max="end">
      <span class="subtle">至</span>
      <input v-model="end" type="date" aria-label="结束日期" :min="start">
    </div>
    <button v-if="clearable && (start || end)" class="btn-link" type="button" @click="change('', '')">不限日期</button>
  </div>
</template>

<style scoped>
.date-range {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 9px 13px;
  max-width: 100%;
}
input[type=date] {
  padding: 6px 8px;
  min-inline-size: 92px;
  max-width: 150px;
  min-width: 0;
}
@media(max-width: 430px) {
  input[type=date] { width: min(130px, 37vw) }
  .segments > button { padding-inline: 8px }
}
</style>
