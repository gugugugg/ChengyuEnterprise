<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { ChevronLeft,ChevronRight } from 'lucide-vue-next'
import { type Campaign,brief,schedule,stages,week } from '@/core/marketing'
import { shop,today } from '@/core/station'
import { useAction } from '@/core/notices'
import { storeQuery } from '@/core/catalog'
import { readPages } from '@/core/rpc'
import { dayLabel,shiftDays,weekStart } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

defineEmits<{close:[];open:[id:string]}>()
const day=ref(today.value)
const month=ref(day.value.slice(0,7))
const paused=ref(false)
const schedules=shallowRef<Campaign[]>([])
const {working,perform,reason}=useAction()
function load() {
  perform(async()=>{
    const rows:Campaign[]=[]
    for await (const p of readPages<Campaign>('promotions',storeQuery())) rows.push(...p.items)
    schedules.value=rows
  },true)
}
function select(date:string) {
  day.value=date
  month.value=date.slice(0,7)
}
function step(by:number) {
  const first=month.value+'-01'
  select(shiftDays(first,by>0?32:-1).slice(0,7)+'-01')
}
const grid=computed(()=>{
  const first=weekStart(month.value+'-01')
  const dates=[]
  for (let i=0;i<42;i++) {
    const date=shiftDays(first,i)
    const current=date.startsWith(month.value)
    if (i>=28&&i%7===0&&!current) break
    const rows=schedules.value.filter(r=>r.starts<=date&&r.ends>=date&&(paused.value||r.status!=='paused')
      &&(!r.days.length||r.days.includes(i%7+1)))
    dates.push({date,current,rows})
  }
  return dates
})
const listed=computed(()=>grid.value.find(r=>r.date===day.value)?.rows||[])
load()
</script>

<template>
  <Modal title="活动日历" size="xl" :subtitle="shop.name" @close="$emit('close')">
    <div class="row-between wrap">
      <div class="row-tight">
        <button class="btn-icon" @click="step(-1)" aria-label="上月"><ChevronLeft :size="18"/></button>
        <h3>{{ month }}</h3>
        <button class="btn-icon" @click="step(1)" aria-label="下月"><ChevronRight :size="18"/></button>
        <button class="btn-link" @click="select(today)">今天</button>
      </div>
      <label class="option"><input type="checkbox" v-model="paused">显示已暂停</label>
    </div>
    <AsyncState :loading="working" :error="reason" @retry="load">
      <div class="calendar">
        <div class="month">
          <span v-for="w in week" :key="w">{{ w }}</span>
          <button v-for="r in grid" :key="r.date" @click="select(r.date)" :aria-pressed="day===r.date"
            :class="{muted:!r.current,current:r.date===today}">
            <span>{{ Number(r.date.slice(-2)) }}</span>
            <small v-if="r.rows.length">{{ r.rows.length }} 项</small>
          </button>
        </div>
        <div class="stack">
          <h3>{{ day }} · {{ dayLabel(day) }}</h3>
          <div v-if="!listed.length" class="notch">当天没有排期</div>
          <button v-for="r in listed" :key="r.id" class="item" @click="$emit('open',r.id)">
            <div class="row-between"><strong>{{ r.name }}</strong><StateTag :value="r.status" :terms="stages"/></div>
            <p>{{ brief(r) }}</p><small>{{ schedule(r) }}</small>
          </button>
        </div>
      </div>
    </AsyncState>
  </Modal>
</template>

<style scoped>
.calendar { display:grid; grid-template-columns:1.6fr 1fr; align-items:start; gap:24px; margin-top:15px }
.month { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:3px }
.month>span { font-size:13px; color:var(--quiet); text-align:center; padding:9px }
.month button { border:1px solid var(--rule); min-height:72px; padding:7px; display:flex; flex-direction:column; align-items:center; gap:5px }
.month button:hover { background:var(--light) }
.month .muted { color:var(--quiet); background:var(--light) }
.month .current { font-weight:650; color:var(--port) }
.month button[aria-pressed=true] { background:var(--port); border-color:var(--port); color:white }
.month small { font-size:12px; padding:2px 5px; color:var(--port); background:var(--foam); border-radius:4px }
.item { display:grid; gap:6px; padding:14px; text-align:left; border:1px solid var(--line) }
.item:hover { background:var(--light) }
.item small { color:var(--quiet) }
@media(max-width:760px){
  .calendar { grid-template-columns:1fr }
  .month button { min-height:58px; padding:3px }
  .month>span { padding-inline:0 }
}
</style>
