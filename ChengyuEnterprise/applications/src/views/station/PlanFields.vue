<script setup lang="ts">
import { computed } from 'vue'
import { cycles,week } from '@/core/work'
import { stores } from '@/core/station'

const plan=defineModel<{
  begin_date:string
  end_date:string
  first_at:string
  repeat_mode:string
  repeat_value:number
  weekdays:number[]
  zone:string
  active:boolean
  catch_up:string
}>({required:true})
const zones=computed(()=>[...new Set(stores.value.map(s=>s.zone))])
const interval:Record<string,string>={month:'月',minutes:'分钟',day:'天'}
</script>

<template>
  <div class="form-grid three">
    <h3 class="span-all">派发时间</h3>
    <label class="field">开始日期<input type="date" required v-model="plan.begin_date"></label>
    <label class="field">首个时刻<input type="time" required v-model="plan.first_at"></label>
    <label class="field">结束日期<input type="date" :min="plan.begin_date" v-model="plan.end_date"></label>
    <label class="field">重复方式<select v-model="plan.repeat_mode" aria-label="重复方式">
      <option v-for="(label,k) in cycles" :key="k" :value="k">{{ label }}</option>
    </select></label>
    <label v-if="interval[plan.repeat_mode]" class="field">间隔（{{ interval[plan.repeat_mode] }}）
      <input type="number" min="1" v-model.number="plan.repeat_value" required>
    </label>
    <label class="field">时区<select v-model="plan.zone" aria-label="计划时区">
      <option v-for="z in zones" :key="z">{{ z }}</option>
    </select></label>
    <div class="row-wide wrap span-all" v-if="plan.repeat_mode==='week'">
      <label v-for="(name,i) in week" :key="name" class="field-inline"><input type="checkbox" :value="i+1" v-model="plan.weekdays">周{{ name }}</label>
    </div>
    <label class="field">错过计划时<select v-model="plan.catch_up" aria-label="错过计划时">
      <option value="latest">仅补最近一次</option><option value="today">仅补当天</option><option value="all">全部补发</option>
    </select></label>
    <label class="field-inline"><input type="checkbox" v-model="plan.active">登记后启用</label>
  </div>
</template>
