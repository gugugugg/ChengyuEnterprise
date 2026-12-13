<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { CalendarDays,Plus,RefreshCw } from 'lucide-vue-next'
import { today,depot,depotId } from '@/core/station'
import { useAction,notify } from '@/core/notices'
import { useList,useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { areas,clock,dockScope,postDock,stages,way,type Card,type Diary,type Visit,type Plan } from '@/core/receiving'
import { qty,shiftDays } from '@/core/format'
import { byWarehouse } from '../stock/stock'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Modal from '@/shared/Modal.vue'
import DepotScope from '@/shared/DepotScope.vue'
import BayClock from './BayClock.vue'
import Booking from './Booking.vue'
import VisitCard from './VisitCard.vue'

const jump=useJump()
const tab=ref(jump.read('view','diary'))
const id=ref(jump.read('id'))
const original=ref(jump.read('purchase'))
const creating=ref(!!original.value)
const day=ref(jump.read('day',today.value))
const stage=ref('')
const area=ref('')
const all=ref(false)
const purchase=ref('')
const plan=ref<Plan>()
const {working,perform,reason}=useAction()
const {data,error,loading,refresh}=useRead<Diary>('inbound/diary',dockScope(()=>({day:day.value,area:area.value})))
const visits=useList<Card>('inbound/visits',dockScope(()=>({
  stage:stage.value,day:all.value?undefined:day.value,area:area.value,purchase:purchase.value,
})))
const counts=computed(()=>data.value?.stages||{})
const pending=computed(()=>data.value?.pending||[])
const chosen=ref<string[]>([])
const candidates=computed(()=>chosen.value.length?chosen.value:pending.value.map(r=>r.id))
const summary=computed(()=>({
  预约总数:data.value?.total,待排期:pending.value.length,待入场:counts.value.booked,
  场内:(counts.value.active||0)+(counts.value.waiting||0)+(counts.value.verified||0),
  已离场:counts.value.cleared,时段交叠:data.value?.overlaps,
}))
function reload(){
  refresh()
  visits.refresh()
}
function closeBooking(){
  creating.value=false
  original.value=''
  jump.consume('purchase')
}
function opened(r:Visit){
  closeBooking()
  tab.value='diary'
  day.value=r.day
  area.value=''
  chosen.value=[]
  reload()
  id.value=r.id
}
function show(key:string){id.value=key}
function update(){
  chosen.value=[]
  reload()
}
function schedule(save=false){
  perform(async()=>{
    const res=await postDock<Plan>(save?'schedule':'preview',{day:day.value,area:area.value,visits:candidates.value})
    if(save){
      notify('已排 '+res.count+' 车',res.waiting.length?'仍待安排 '+res.waiting.length+' 车':day.value)
      plan.value=undefined
      update()
    }else plan.value=res
  },save)
}
watch([day,area,depotId],()=>{chosen.value=[]})
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>{{byWarehouse()?'到货月台':'到货预约'}}</h1><p>{{depot.name}}　/　预约、排位与卸货</p></div>
      <div class="actions">
        <DepotScope/>
        <button class="btn" @click="reload"><RefreshCw :size="16"/>刷新</button>
        <RouterLink class="btn" :to="way('inbound')">承运联</RouterLink>
        <button class="btn-primary" @click="creating=true"><Plus :size="16"/>新建预约</button>
      </div>
    </header>
    <div class="surface">
      <div class="tools">
        <button class="btn btn-small" @click="day=shiftDays(day,-1)">前一天</button>
        <input type="date" aria-label="到货日" v-model="day">
        <button class="btn btn-small" @click="day=shiftDays(day,1)">后一天</button>
        <button class="btn-link" @click="day=today">今天</button>
        <select aria-label="温层" v-model="area"><option value="">全部温层</option>
          <option v-for="(name,k) in areas" :key="k" :value="k">{{name}}</option>
        </select>
        <span class="grow"/>
        <button class="btn" :disabled="!pending.length||working" @click="schedule()">
          <CalendarDays :size="15"/>试排 {{candidates.length}} 车</button>
      </div>
      <dl class="paper-band">
        <div v-for="(n,label) in summary" :key="label"><dt>{{label}}</dt><dd>{{n||0}}</dd></div>
      </dl>
      <nav class="tabs">
        <button :aria-pressed="tab==='diary'" @click="tab='diary'">月台日程</button>
        <button :aria-pressed="tab==='visits'" @click="tab='visits'">预约台账</button>
        <span v-if="area" class="subtle">{{areas[area]}}</span>
      </nav>
      <AsyncState v-if="tab==='diary'" :loading :error @retry="refresh">
        <div v-if="pending.length" class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>试排</th><th>待排车辆</th><th>发货人</th><th>温层 · 车长</th><th>可开始时段</th>
              <th class="num">用时</th><th/></tr></thead>
            <tbody><tr v-for="r in pending" :key="r.id">
              <td><input type="checkbox" v-model="chosen" :value="r.id" :aria-label="'试排'+r.id"></td>
              <td><button class="btn-link" @click="show(r.id)">{{r.plate||r.carrier}}</button>
                <p class="subtle">{{r.id}}</p></td>
              <td>{{r.sender}}</td><td>{{areas[r.area]}} · {{r.trailer/1000}} 米{{r.lift?' · 升降台':''}}</td>
              <td>{{r.from}}–{{r.to}}</td><td class="num">{{r.duration}} 分</td>
              <td><button class="btn-link" @click="show(r.id)">办理</button></td>
            </tr></tbody>
          </table>
        </div>
        <BayClock v-if="data" :data @open="show" @changed="reload"/>
      </AsyncState>
      <template v-else>
        <div class="tools">
          <SearchInput v-model="visits.search.value" placeholder="发货人、预约、运单或车牌" @submit="visits.find"/>
          <input v-model.trim="purchase" type="search" placeholder="采购单号" aria-label="采购单号">
          <select v-model="stage" aria-label="预约状态"><option value="">全部状态</option>
            <option v-for="([name],k) in stages" :key="k" :value="k">{{name}}</option>
          </select>
          <label class="row-tight"><input v-model="all" type="checkbox">跨日查询</label>
        </div>
        <RecordSet :source="visits" label="暂无到货预约" hint="选用待收采购单登记车辆，也可从采购订单直接约车。">
          <template #default="{items}">
            <div class="grid-wrap"><table class="grid-table">
              <thead><tr><th>承运方</th><th>车牌 / 运单</th><th>发货人</th><th>到货日</th><th>月台</th>
                <th class="num">预约量</th><th>进度</th><th/></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><button class="btn-link" @click="show(r.id)">{{r.carrier}}</button><p class="subtle">{{r.id}}</p></td>
                <td>{{r.plate||'—'}}<p class="subtle">{{r.waybill}}</p></td>
                <td>{{r.sender}}</td><td>{{r.day}}<p class="subtle">{{r.from}}–{{r.to}}</p></td>
                <td>{{r.bay||'待排'}} · {{areas[r.area]}}<p v-if="r.bay" class="subtle">{{r.arrival}}–{{r.finish}}</p></td>
                <td class="num">{{qty(r.quantity_milli)}}<p class="subtle">{{r.count}} 项</p></td>
                <td><StateTag :value="r.stage" :terms="stages"/></td><td><button class="btn-link" @click="show(r.id)">办理</button></td>
              </tr></tbody>
            </table></div>
          </template>
        </RecordSet>
      </template>
    </div>
    <Modal v-if="plan" title="月台试排" :subtitle="plan.date+' · '+depot.name" size="lg"
      :submit="'确认排位 '+plan.count+' 车'" :pending="working" :disabled="!plan.count" :error="reason"
      @close="plan=undefined" @submit="schedule(true)">
      <div class="stack">
        <p>待排 {{candidates.length}} 车　可排 {{plan.count}} 车　共等候 {{plan.waiting_minutes}} 分钟</p>
        <div class="grid-wrap"><table class="grid-table">
          <thead><tr><th>车辆</th><th>发货人</th><th>月台</th><th>开卸</th><th>结束</th><th>清场</th><th>等候</th></tr></thead>
          <tbody><tr v-for="r in plan.calendar" :key="r.ref">
            <td>{{r.plate||r.ref}}</td><td>{{r.sender}}</td><td>{{r.bay}}</td>
            <td>{{r.arrival}}</td><td>{{clock(r.finish)}}</td><td>{{r.departure}}</td><td>{{r.waiting}} 分</td>
          </tr></tbody>
        </table></div>
        <div v-for="r in plan.waiting" :key="r.id" class="paper-control">
          <span>未分配</span><b>{{r.carrier}}　{{r.plate}}</b>
          <span>{{areas[r.area]}}　{{r.trailer/1000}} 米　{{r.from}}–{{r.to}}</span>
        </div>
      </div>
    </Modal>
    <Booking v-if="creating" :day :purchase="original" @close="closeBooking" @done="opened"/>
    <VisitCard v-if="id" :id :key="id" @close="id=''" @changed="update" @rescheduled="opened"/>
  </section>
</template>
