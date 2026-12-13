<script setup lang="ts">
import { computed, ref } from 'vue'
import { Building2, Plus, ScanLine } from 'lucide-vue-next'
import { current } from '@/core/district'
import { period, progress, sqm, units, type Lease, type Offer, type Plan, type Unit } from '@/core/mall'
import { numeric, percent, shiftDays } from '@/core/format'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { shop, storeShort, today } from '@/core/station'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import UnitCalendar from './UnitCalendar.vue'
import LeaseStart from './LeaseStart.vue'
import LeaseDrawer from './LeaseDrawer.vue'
import Allocation from './Allocation.vue'
import AddUnit from './AddUnit.vue'

const jump=useJump()
const tenant=ref(jump.read('tenant'))
const id=ref(jump.read('id'))
const zone=ref('')
const q=ref('')
const level=ref('')
const date=ref(today.value)
const end=ref(shiftDays(today.value,29))
const area=ref('')
const equipment=ref('')
const state=ref('')
const tab=ref(tenant.value?'leases':'floor')
const selected=ref<Unit>()
const start=ref<{unit:string;first:string;last:string;space:number}>()
const creating=ref(false)
const allocation=ref(false)
const plan=useRead<Plan>('mall/units',current(()=>({date:date.value,q:q.value,zone:zone.value})))
const offers=useRead<{offers:Offer[]}>('mall/vacancies',current(()=>({
  from:date.value,to:end.value,area:area.value?Math.round(Number(area.value)*100):undefined,
  facilities:equipment.value.split(/[、，,\s]+/).join(','),
})),()=>tab.value==='offers')
const rentals=useList<Lease>('mall/leases',current(()=>({
  tenant:tenant.value,status:state.value,floor:level.value,zone:zone.value,
})),{enabled:()=>tab.value==='leases'})
const rows=computed(()=>plan.data.value?.rows.filter(r=>!level.value||r.floor===level.value))
const totals=computed(()=>plan.data.value?.totals)
function reserve(payload:{unit:string;first:string;last:string;space:number}){
  selected.value=undefined
  start.value=payload
}
function refresh(){
  plan.refresh()
  if(tab.value==='leases')rentals.refresh()
  if(tab.value==='offers')offers.refresh()
}
function show(key:string){
  start.value=undefined
  selected.value=undefined
  id.value=key
}
function added(key:string){
  show(key)
  refresh()
}
function view(unit:Unit){
  creating.value=false
  selected.value=unit
  refresh()
}
function reset(){
  zone.value=level.value=state.value=tenant.value=q.value=area.value=equipment.value=''
  date.value=today.value
  end.value=shiftDays(today.value,29)
  jump.consume('tenant')
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>铺位与开柜</h1><p>{{storeShort(shop)}}　/　招商与楼面管理</p></div>
      <div class="actions">
        <button class="btn" @click="allocation=true"><ScanLine :size="16"/>查商品归属</button>
        <button class="btn" @click="creating=true"><Building2 :size="16"/>新增铺位</button>
        <button class="btn-primary" @click="tab='offers'"><Plus :size="16"/>找铺开柜</button>
      </div>
    </header>
    <dl v-if="totals" class="paper-band">
      <div><dt>登记铺位</dt><dd>{{numeric(totals.units)}} <span>处</span></dd></div>
      <div><dt>经营柜数</dt><dd>{{numeric(totals.counters)}}</dd></div>
      <div><dt>已用面积</dt><dd>{{sqm(totals.assigned)}} <span>㎡</span></dd></div>
      <div><dt>可用面积</dt><dd>{{sqm(totals.available)}} <span>㎡</span></dd></div>
    </dl>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="tab==='floor'" @click="tab='floor'">楼层清册</button>
        <button :aria-pressed="tab==='offers'" @click="tab='offers'">空铺查期</button>
        <button :aria-pressed="tab==='leases'" @click="tab='leases'">经营登记</button>
      </nav>
      <div class="tools">
        <label v-if="tab!=='leases'" class="row-tight">{{tab==='floor'?'查看日':'进场日'}} <input type="date" v-model="date"></label>
        <template v-if="tab==='offers'">
          <label class="row-tight">至 <input type="date" v-model="end" :min="date"></label>
          <input type="number" v-model="area" placeholder="所需面积 ㎡" aria-label="所需面积" step="0.01">
          <input v-model="equipment" placeholder="设施，如电表、空调" aria-label="设施">
        </template>
        <template v-else>
          <select v-model="level" aria-label="楼层"><option value="">全部楼层</option>
            <option v-for="f in plan.data.value?.floors" :key="f.floor" :value="f.floor">{{f.floor}}</option>
          </select>
          <input v-model.trim="zone" aria-label="分区" placeholder="分区">
          <input v-if="tab==='floor'" v-model.trim="q" type="search" aria-label="查找铺位" placeholder="铺码、铺名或品牌">
          <template v-else>
            <input v-model.trim="tenant" aria-label="商户号" placeholder="商户号">
            <select v-model="state" aria-label="进度"><option value="">全部进度</option>
              <option v-for="k in ['applied','reserved','operating','leaving','ended','withdrawn']" :key="k" :value="k">{{progress[k][0]}}</option>
            </select>
          </template>
        </template>
        <button class="btn-link" @click="reset">重置</button>
      </div>
      <AsyncState v-if="tab==='floor'" :error="plan.error.value" :loading="plan.loading.value" :empty="!rows?.length"
        label="当前日期没有符合条件的铺位" @retry="plan.refresh">
        <div class="floor-list">
          <template v-for="f in plan.data.value?.floors" :key="f.floor">
            <section v-if="!level||level===f.floor">
              <header class="row-between wrap">
                <h2>{{f.floor}}</h2>
                <p class="gloss">{{f.counters}} 柜　·　{{f.empty}} 空铺　·　已用 {{percent(f.utilization_bp)}}</p>
              </header>
              <div class="premises">
                <button class="unit" v-for="r in rows?.filter(x=>x.floor===f.floor)" :key="r.code" @click="selected=r">
                  <span class="row-between"><strong>{{r.code}}</strong><StateTag :value="r.state" :terms="progress"/></span>
                  <span>{{r.brands.join('、')||r.name}}</span>
                  <small class="subtle">{{r.zone}}　·　{{units[r.kind]||r.kind}}　·　{{sqm(r.area)}} ㎡</small>
                  <span class="track"><span :style="{width:Math.min(100,r.utilization_bp/100)+'%'}"></span></span>
                  <small>{{r.available?'可用 '+sqm(r.available)+' ㎡':r.line_leader}}</small>
                </button>
              </div>
            </section>
          </template>
        </div>
      </AsyncState>
      <AsyncState v-else-if="tab==='offers'" :error="offers.error.value" :loading="offers.loading.value"
        :empty="!offers.data.value?.offers.length" label="未找到整个时段内均可用的铺位" @retry="offers.refresh">
        <div class="grid-wrap"><table class="grid-table">
          <thead><tr><th>铺位</th><th>分区</th><th>设施</th><th class="num">总面积 ㎡</th><th class="num">可用 ㎡</th><th>负责人</th><th></th></tr></thead>
          <tbody><tr v-for="u in offers.data.value?.offers" :key="u.code">
            <td><button class="btn-link" @click="selected=u">{{u.code}} · {{u.name}}</button></td>
            <td>{{u.floor}} {{u.zone}}</td><td>{{u.facilities.join('、')}}</td>
            <td class="num">{{sqm(u.area)}}</td><td class="num">{{sqm(u.available)}}</td><td>{{u.line_leader}}</td>
            <td><button class="btn-link" @click="reserve({unit:u.code,first:date,last:end,space:area?Math.round(Number(area)*100):u.available})">登记开柜</button></td>
          </tr></tbody>
        </table></div>
      </AsyncState>
      <RecordSet v-else :source="rentals" label="暂无匹配的经营登记">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>经营柜</th><th>商户</th><th>铺位</th><th>经营期</th><th class="num">面积 ㎡</th><th>进度</th><th></th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="btn-link" @click="show(r.id)">{{r.trade_name}}</button><p class="subtle">{{r.external_code}}</p></td>
              <td>{{r.enterprise}}</td><td>{{r.unit}} · {{r.zone}}</td><td>{{period(r.starts,r.ends)}}</td>
              <td class="num">{{sqm(r.space)}}</td><td><StateTag :terms="progress" :value="r.status"/></td>
              <td><button class="btn-link" @click="show(r.id)">查办</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <UnitCalendar v-if="selected" :unit="selected" :first="date" :through="end" @close="selected=undefined" @show="show" @reserve="reserve"/>
    <LeaseStart v-if="start" v-bind="start" @close="start=undefined" @created="added"/>
    <LeaseDrawer v-if="id" :id="id" @close="id='';jump.consume('id')" @changed="refresh"/>
    <Allocation v-if="allocation" @close="allocation=false" @show="allocation=false;show($event)"/>
    <AddUnit v-if="creating" @close="creating=false" @done="view"/>
  </section>
</template>

<style scoped>
.floor-list{display:grid;gap:24px;padding:var(--space)}
.premises{display:grid;grid-template-columns:repeat(auto-fill,minmax(215px,1fr));gap:12px;margin-top:12px}
.unit{display:grid;align-content:start;gap:8px;background:white;text-align:left;border:1px solid var(--rule);border-radius:8px;padding:14px}
.unit:hover,.unit:focus-visible{border-color:var(--ink)}
.unit strong{font-size:16px}
.unit small{font-size:12px}
.track{height:4px;background:var(--line);border-radius:4px;overflow:hidden}
.track span{display:block;height:100%;background:#26817d}
</style>
