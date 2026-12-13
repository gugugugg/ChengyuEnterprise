<script setup lang="ts">
import { computed,ref } from 'vue'
import { areas,actions,change,chargeStates,dockScope,stages,way,type Visit,type Fee } from '@/core/receiving'
import { useAction,notify } from '@/core/notices'
import { stamp,money,qty } from '@/core/format'
import { useRead } from '@/core/lists'
import { depotCurrency as unit } from '@/core/station'
import { purchasingRoute } from '../stock/stock'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import StateTag from '@/shared/StateTag.vue'
import GoodsNote from '../purchase/GoodsNote.vue'
import Booking from './Booking.vue'
import GateDesk from './GateDesk.vue'
import Intake from './Intake.vue'
import Stow from './Stow.vue'
import Cartons from './Cartons.vue'
import ExitForm from './ExitForm.vue'
import FeeSummary from './FeeSummary.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];rescheduled:[r:Visit]}>()
const {data:r,loading,error,refresh}=useRead<Visit>(()=>'inbound/visits/'+props.id,dockScope())
const tab=ref('items')
const action=ref('')
const carton=ref('')
const receipt=ref('')
const stow=ref<InstanceType<typeof Stow>>()
const {working,perform,reason}=useAction()
const canMove=computed(()=>['booked','pending','waiting'].includes(r.value?.stage||''))
const canRevise=computed(()=>['booked','pending','absent'].includes(r.value?.stage||''))
const actionsForDay:Record<string,[string,string]>={
  pending:['appoint','指定月台'],booked:['arrive','车辆入场'],waiting:['unload','开始卸货'],
  active:['intake','卸货验收'],verified:['exit','办理离场'],
}
const next=computed(()=>actionsForDay[r.value?.stage||''])
const tabs={items:'装车与实收',stow:'装托与上架',timeline:'进出记录',settled:'承运联'}
const totals=computed(()=>{
  const lines=r.value?.lines||[]
  return {
    accepted:lines.reduce((s,l)=>s+(l.accepted_milli||0),0),
    rejected:lines.reduce((s,l)=>s+(l.rejected_milli||0),0),
    recorded:lines.some(l=>l.accepted_milli!=null),
    boxes:r.value?.locations.reduce((s,m)=>s+(['held','placed'].includes(m.status)?m.cartons:0),0),
  }
})
const fees=computed(()=>(r.value?.charges||[]).map(c=>({
  ...c,details:JSON.parse(c.fee) as Fee,
})))
function updated(){
  action.value=''
  refresh()
  emit('changed')
}
function accepted(done:boolean){
  tab.value=done&&r.value?.locations.length?'stow':'items'
  updated()
}
function cancel(text:string){
  perform(async()=>{
    const result=await change(props.id,action.value,{reason:text})
    notify(stages[result.stage][0],result.id)
    updated()
  },true)
}
function reschedule(row:Visit){
  action.value=''
  refresh()
  emit('rescheduled',row)
}
</script>

<template>
  <Modal size="xl" :title="r?.carrier||'到货预约'" :subtitle="id" @close="emit('close')">
    <AsyncState :loading="loading&&!r" :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="actions">
          <StateTag :terms="stages" :value="r.stage" dot/>
          <b>{{r.plate||'未报车牌'}}　{{r.driver}}</b>
          <span>{{r.day}}　{{r.bay||'待排'}} · {{areas[r.area]}}</span>
          <span v-if="r.bay">{{r.arrival}}–{{r.finish}}　清场 {{r.release}}</span>
          <span v-else>{{r.from}}–{{r.to}} 可卸　需 {{r.duration}} 分钟</span>
          <span class="grow"/><span class="subtle">{{r.waybill}}</span>
        </div>
        <dl class="paper-band dark">
          <div><dt>预约量 · {{r.lines.length}} 项</dt><dd>{{qty(r.pieces)}}</dd></div>
          <div><dt>实收量</dt><dd>{{totals.recorded?qty(totals.accepted):'—'}}</dd></div>
          <div><dt>拒收量</dt><dd>{{totals.recorded?qty(totals.rejected):'—'}}</dd></div>
          <div><dt>上架指引箱数</dt><dd>{{totals.boxes}}</dd></div>
          <div><dt>承运联金额 · {{unit}}</dt><dd>{{money(r.handling_fee,unit)}}</dd></div>
        </dl>
        <nav class="tabs">
          <button v-for="(label,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{label}}</button>
        </nav>
        <template v-if="tab==='items'">
          <div class="actions">
            <b>{{r.sender}}</b><span>车长 {{r.trailer/1000}} 米　{{r.lift?'需升降台':''}}</span>
            <span class="grow"/><span class="subtle">{{r.notes}}</span>
          </div>
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr><th>采购单</th><th>商品</th><th>生产批号</th><th class="num">预约</th>
              <th class="num">实收</th><th class="num">拒收</th><th>质检 / 测温</th><th>验收单</th></tr></thead>
            <tbody><tr v-for="l in r.lines" :key="l.sequence">
              <td><RouterLink class="btn-link" :to="{path:purchasingRoute(),query:{id:l.purchase}}">{{l.purchase}}</RouterLink>
                <p class="subtle">第 {{l.position}} 行</p></td>
              <td>{{l.name}} · {{l.unit}}<p><button class="btn-link" @click="carton=l.sku">{{l.sku}} 箱规</button></p></td>
              <td>{{l.batch||'—'}}<p class="subtle">{{l.expiry}}</p></td>
              <td class="num">{{qty(l.quantity)}}</td>
              <td class="num">{{qty(l.accepted_milli)}}</td><td class="num">{{qty(l.rejected_milli)}}</td>
              <td>{{l.inspection?'待验':l.grade}}　{{l.temperature!=null?l.temperature+' ℃':''}}
                <p class="subtle">{{l.memo}}</p></td>
              <td><button v-if="l.receipt" class="btn-link" @click="receipt=l.receipt">{{l.receipt}}</button>
                <span class="subtle" v-else>未入账</span></td>
            </tr></tbody>
          </table></div>
          <p class="subtle">登记 {{r.agent}} · {{stamp(r.created)}}　入场 {{stamp(r.gate_in)}}　开卸 {{stamp(r.work_start)}}　验收 {{stamp(r.work_finish)}}</p>
        </template>
        <Stow v-else-if="tab==='stow'" ref="stow" :visit="r" @carton="carton=$event" @changed="updated"/>
        <template v-else-if="tab==='timeline'">
          <div v-for="s in r.history" :key="s.seq" class="paper-control">
            <span class="stub-number">{{s.seq}}</span><b>{{actions[s.stage]||s.stage}}</b>
            <span>{{s.operator}}</span><span class="grow"/>
            <span v-if="s.changes.bay">{{s.changes.bay}}</span>
            <span v-if="s.changes.from">{{s.changes.from}} → {{s.changes.to}}</span>
            <span>{{s.reason}}</span><span class="subtle">{{stamp(s.stamp)}}</span>
          </div>
        </template>
        <template v-else>
          <div v-if="!fees.length" class="subtle">本车尚无收费记录。</div>
          <div v-for="c in fees" :key="c.id" class="stack">
            <div class="actions">
              <StateTag :value="c.status" :terms="chargeStates"/>
              <RouterLink class="btn-link" :to="{path:way('inbound'),query:{carrier:c.carrier,day:c.day}}">{{c.id}}</RouterLink>
              <span>{{c.day}}　{{c.reference}}</span><span class="grow"/>出场 {{stamp(r.gate_out)}}
            </div>
            <FeeSummary :fee="c.details" :unit="c.currency"/>
          </div>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <button class="btn-link" v-if="canRevise" @click="action='revise'">改约</button>
        <button class="btn-link" v-if="canMove" @click="action='cancel'">取消预约</button>
        <button class="btn-link" v-if="r.stage==='booked'" @click="action='absent'">登记失约</button>
        <span class="grow"/>
        <button class="btn" v-if="canMove&&r.stage!=='pending'" @click="action='appoint'">调整月台</button>
        <button class="btn" @click="emit('close')">关闭</button>
        <button v-if="next" class="btn-primary" @click="action=next[0]">{{next[1]}}</button>
      </template>
    </template>
  </Modal>
  <template v-if="r">
    <Booking v-if="action==='revise'" :day="r.day" :revise="r" @close="action=''" @done="reschedule"/>
    <Intake v-if="action==='intake'" :visit="r" @close="action=''" @saved="accepted"/>
    <GateDesk v-if="['arrive','unload','appoint'].includes(action)" :action :visit="r" @saved="updated" @close="action=''"/>
    <OfficeNote v-if="['cancel','absent'].includes(action)" :title="action==='absent'?'登记失约':'取消预约'"
      :subtitle="r.carrier+'　'+r.plate" :error="reason" :pending="working" prompt="原因" @close="action=''" @save="cancel"/>
    <ExitForm v-if="action==='exit'" :visit="r" @saved="tab='settled';updated()" @close="action=''"/>
  </template>
  <GoodsNote v-if="receipt" :id="receipt" @close="receipt=''"/>
  <Cartons v-if="carton" :sku="carton" @close="carton=''" @saved="stow?.measure()"/>
</template>
