<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { current } from '@/core/district'
import { useRead } from '@/core/lists'
import { today } from '@/core/station'
import { ranges, type Values } from '@/core/workbooks'

const props=defineProps<{periodic?:boolean;planning?:boolean}>()
const values=defineModel<Values>({required:true})
const mode=ref(values.value.month?'fixed':values.value.from?'days':String(values.value.range||'month'))
const month=ref(String(values.value.month||today.value.slice(0,7)))
const start=ref(String(values.value.from||month.value+'-01'))
const end=ref(String(values.value.to||today.value))
const target=ref(String(values.value.target||''))
const dates=computed<Values>(()=>{
  const span:Values={}
  if(mode.value==='fixed')span.month=month.value
  else if(mode.value==='days'){
    span.from=start.value
    span.to=end.value
  }else span.range=mode.value
  if(target.value)span.target=target.value
  return span
})
const {data}=useRead<{items:{id:string;name:string}[]}>('targets',current(),()=>!!props.planning)
watch(dates,v=>{values.value=v})
</script>

<template>
  <label class="field-inline">
    取数期间
    <select v-model="mode">
      <option v-for="(name,k) in ranges" :key="k" :value="k">{{name}}</option>
      <option v-if="!periodic" value="fixed">指定月份</option>
      <option v-if="!periodic" value="days">起止日期</option>
    </select>
  </label>
  <input v-if="mode==='fixed'" v-model="month" type="month" required aria-label="报表月份">
  <template v-if="mode==='days'">
    <input type="date" v-model="start" required aria-label="起日">
    至 <input type="date" v-model="end" required aria-label="止日">
  </template>
  <label v-if="planning" class="field-inline">目标单
    <input list="sheet-targets" v-model.trim="target" placeholder="选择经营目标单">
    <datalist id="sheet-targets">
      <option v-for="r in data?.items" :key="r.id" :value="r.id">{{r.name}}</option>
    </datalist>
  </label>
</template>
