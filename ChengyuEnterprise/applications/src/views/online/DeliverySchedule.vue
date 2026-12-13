<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { ChevronLeft,ChevronRight,Copy,Plus,Truck } from 'lucide-vue-next'
import { type Slot,type Tariff,type WebOrder,phases,command } from '@/core/commerce'
import { useList,useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { doc,post } from '@/core/rpc'
import { today,storeName } from '@/core/station'
import { shiftDays,weekStart,dayLabel,stamp,qty } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import ShippingRates from './ShippingRates.vue'

type Schedule=Pick<Slot,'day'|'service'|'zone'|'capacity'|'booked'|'in_route'|'delivered'|'remaining'>
interface Detail extends Slot {
  orders:Pick<WebOrder,'id'|'recipient'|'phone'|'status'|'weight_grams'>[]
}
const props=defineProps<{store:string}>()
defineEmits<{open:[id:string]}>()
const start=ref(weekStart(today.value))
const date=ref(today.value)
const selected=ref('')
const modal=ref('')
const service=ref('standard')
const enabled=ref(true)
const begins=ref('09:00')
const ends=ref('12:00')
const district=ref('')
const limit=ref(16)
const lead=ref(60)
const notes=ref('')
const copyFrom=ref('')
const copyTo=ref('')
const weekdays=ref(false)
const {perform,reason,working}=useAction()
const {data:diary,loading,error,refresh}=useRead<Schedule[]>('online/diary',()=>({
  store_id:props.store,from:start.value,to:shiftDays(start.value,6),
}))
const dayRows=useList<Slot>('online/windows',()=>({store_id:props.store,from:date.value,to:date.value}))
const rates=useList<Tariff>('online/tariffs',()=>({store_id:props.store,state:'active'}))
const cards=computed(()=>{
  const services:Record<string,string>={standard:'同城标准'}
  for (const r of rates.items.value) services[r.service]=r.name
  return services
})
const {data:record,error:fault,loading:reading,refresh:reload}=useRead<Detail>(
  ()=>doc('online/windows',selected.value),()=>({store_id:props.store}),()=>!!selected.value)
const week=computed(()=>Array.from({length:7},(_,n)=>{
  const day=shiftDays(start.value,n)
  const periods=(diary.value||[]).filter(s=>s.day===day)
  const total=periods.reduce((sum,s)=>sum+s.capacity,0)
  const remaining=periods.reduce((sum,s)=>sum+s.remaining,0)
  return {day,total,remaining,used:total-remaining}
}))
watch(record,row=>{
  if (row) {
    limit.value=row.capacity
    enabled.value=row.enabled
    notes.value=row.notes||''
    district.value=row.zone||''
  }
})
function move(offset:number) {
  date.value=offset?shiftDays(date.value,offset):today.value
  start.value=weekStart(date.value)
}
function show(kind:string,id='') {
  reason.value=''
  selected.value=id
  modal.value=kind
  if (kind==='create') {
    service.value='standard'
    limit.value=16
    lead.value=60
    district.value=notes.value=''
  }
  if (kind==='copy') {
    copyFrom.value=copyTo.value=shiftDays(date.value,1)
    weekdays.value=false
  }
}
function close() {
  modal.value=selected.value=''
}
function update() {
  dayRows.refresh()
  refresh()
  close()
}
function save() {
  perform(async()=>{
    const common={...command(props.store),capacity:limit.value,district:district.value||undefined,notes:notes.value}
    let row:Slot
    if (selected.value) {
      row=await post<Slot>(doc('online/windows',selected.value,'adjust'),{...common,enabled:enabled.value})
    } else {
      row=await post<Slot>('online/windows',{
        ...common,day:date.value,starts:begins.value,ends:ends.value,service:service.value,lead_minutes:lead.value,
      })
    }
    notify('配送时段已登记',row.day+' '+row.starts+'–'+row.ends)
    update()
  },true)
}
function duplicate() {
  perform(async()=>{
    const rows=await post<Slot[]>('online/duplicate-windows',{
      ...command(props.store),source:date.value,from:copyFrom.value,to:copyTo.value,weekdays:weekdays.value,
    })
    notify('已新增 '+rows.length+' 个配送时段')
    if (rows.length) {
      date.value=rows[0].day
      start.value=weekStart(date.value)
    }
    update()
  },true)
}
</script>

<template>
  <section class="surface">
    <div class="tools">
      <button class="btn-icon" aria-label="上一周" @click="move(-7)"><ChevronLeft :size="17"/></button>
      <input type="date" aria-label="配送日" v-model="date" @change="start=weekStart(date||today)">
      <button class="btn-icon" aria-label="下一周" @click="move(7)"><ChevronRight :size="17"/></button>
      <button class="btn-link" @click="move(0)">今天</button><span class="grow"/>
      <button class="btn" @click="show('rates')"><Truck :size="16"/>运费标准</button>
      <button class="btn" :disabled="!dayRows.total.value" @click="show('copy')"><Copy :size="16"/>复制当天</button>
      <button class="btn-primary" @click="show('create')"><Plus :size="16"/>新增时段</button>
    </div>
    <AsyncState :loading :error @retry="refresh" inline>
      <div class="week">
        <button v-for="item in week" :key="item.day" :aria-pressed="date===item.day" @click="date=item.day">
          <span>{{ dayLabel(item.day) }}　{{ item.day.slice(5) }}</span>
          <strong>{{ item.total?'余 '+item.remaining+' 单':'未排期' }}</strong>
          <span class="capacity"><i :style="{width:(item.total?item.used/item.total*100:0)+'%'}"/></span>
          <small v-if="item.total">已用 {{ item.used }} / {{ item.total }}</small><small v-else>暂无运力</small>
        </button>
      </div>
    </AsyncState>
    <RecordSet :source="dayRows" v-slot="{items}" label="这一天尚未设置配送时段" hint="新增时段，或选择其他日期复制排期">
      <table class="grid-table">
        <thead><tr>
          <th>配送时段 / 截单</th><th>服务</th><th>配送区</th><th class="num">容量</th>
          <th class="num">预约</th><th class="num">在途</th><th class="num">送达</th><th class="num">剩余</th><th class="stick">操作</th>
        </tr></thead>
        <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="show('adjust',r.id)">
          <td><strong>{{ r.starts.slice(0,5) }}–{{ r.ends.slice(0,5) }}</strong><span class="aux">{{ stamp(r.cutoff) }} 截单</span></td>
          <td>{{ cards[r.service]||r.service }}<span class="aux">{{ r.notes }}</span></td><td>{{ r.zone||'全区' }}</td>
          <td class="num">{{ r.capacity }}</td><td class="num">{{ r.booked }}</td>
          <td class="num">{{ r.in_route }}</td><td class="num">{{ r.delivered }}</td>
          <td class="num weight">{{ r.enabled?r.remaining:'已停用' }}</td>
          <td class="stick fit"><button class="btn-link">订单与调整</button></td>
        </tr></tbody>
      </table>
    </RecordSet>
  </section>
  <Modal v-if="modal==='copy'" title="复制当日排期" :subtitle="storeName(store)+' · '+date" :pending="working" :error="reason"
    submit="复制时段" @close="close" @submit="duplicate">
    <div class="stack">
      <div class="form-grid">
        <label class="field">起始配送日<input type="date" v-model="copyFrom" required></label>
        <label class="field">结束配送日<input type="date" v-model="copyTo" :min="copyFrom" required></label>
      </div>
      <label class="row-tight"><input v-model="weekdays" type="checkbox">跳过周六、周日</label>
      <p class="gloss">沿用各时段服务和区域，新增时段的截单时间默认提前一小时。</p>
    </div>
  </Modal>
  <Modal v-if="modal==='adjust'||modal==='create'" :title="selected?'调整配送时段':'新增配送时段'" :subtitle="storeName(store)+' · '+date"
    :pending="working" :error="reason" :disabled="!!selected&&!record" submit="保存时段" :size="selected?'lg':'md'" @close="close" @submit="save">
    <AsyncState :loading="reading" :error="fault" @retry="reload">
      <div class="stack">
        <div v-if="record" class="row-between">
          <strong>{{ record.starts }}–{{ record.ends }} · {{ cards[record.service]||record.service }}</strong>
          <DocRef :code="record.id"/>
        </div>
        <div class="form-grid">
          <template v-if="!selected">
            <label class="field">开始时间<input type="time" v-model="begins" required></label>
            <label class="field">结束时间<input type="time" v-model="ends" required></label>
            <label class="field">配送服务
              <select v-model="service"><option v-for="(name,key) in cards" :key :value="key">{{ name }}</option></select>
            </label>
            <label class="field">提前截单（分钟）<input type="number" min="0" v-model="lead" required></label>
          </template>
          <label class="field">配送区<input v-model.trim="district" placeholder="全区"></label>
          <label class="field">订单容量<input type="number" min="1" v-model="limit" required></label>
          <label class="field span-all">备注<input v-model.trim="notes"></label>
          <label class="row-tight" v-if="record"><input type="checkbox" v-model="enabled">接受预约</label>
        </div>
        <div class="grid-wrap line" v-if="record?.orders.length">
          <table class="grid-table">
            <thead><tr><th>订单号</th><th>收货人</th><th class="num">重量（kg）</th><th>状态</th></tr></thead>
            <tbody><tr v-for="o in record.orders" :key="o.id">
              <td><DocRef :code="o.id" link @open="$emit('open',o.id)"/></td>
              <td>{{ o.recipient }}<span class="aux">{{ o.phone }}</span></td>
              <td class="num">{{ qty(o.weight_grams) }}</td><td><StateTag :value="o.status" :terms="phases"/></td>
            </tr></tbody>
          </table>
        </div>
      </div>
    </AsyncState>
  </Modal>
  <ShippingRates v-if="modal==='rates'" :store @close="close" @changed="rates.refresh"/>
</template>

<style scoped>
.week { display:grid; gap:8px; grid-template-columns:repeat(7,minmax(124px,1fr)); overflow:auto; padding:var(--space); border-bottom:1px solid var(--line) }
.week button { display:grid; gap:8px; padding:12px; text-align:left; border:1px solid var(--line); border-radius:6px }
.week button:hover,.week button[aria-pressed=true] { background:var(--foam); border-color:var(--sea) }
.week button>strong { font-size:16px }
.capacity { height:5px; border-radius:4px; background:var(--mist) }
.capacity i { display:block; border-radius:inherit; height:100%; background:var(--sea) }
</style>
