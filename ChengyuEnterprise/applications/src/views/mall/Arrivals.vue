<script setup lang="ts">
import { ref } from 'vue'
import { BookOpenCheck, Plus, Upload } from 'lucide-vue-next'
import { current } from '@/core/district'
import { desks, type Arrival, type Alias, type Volume } from '@/core/concourse'
import { period } from '@/core/mall'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import { money, stamp } from '@/core/format'
import { shop, currency, storeShort } from '@/core/station'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import ArrivalDrawer from './ArrivalDrawer.vue'
import VolumeDrawer from './VolumeDrawer.vue'
import ExchangeForm from './ExchangeForm.vue'

const jump=useJump()
const tab=ref(jump.read('volume')?'packages':'arrivals')
const reference=ref('')
const machine=ref('')
const date=ref('')
const id=ref(jump.read('id'))
const folder=ref(jump.read('volume'))
const action=ref('')
const arrivals=useList<Arrival>('mall/arrivals',current(()=>({
  machine:machine.value,business_date:date.value,reference:reference.value,
})),{enabled:()=>tab.value==='arrivals'})
const media=useList<Volume>('mall/packages',current(()=>({
  machine:machine.value,reference:reference.value,source_date:date.value,
})),{enabled:()=>tab.value==='packages'})
const aliases=useList<Alias>('mall/aliases',current(()=>({
  printed:reference.value,terminal:machine.value,
})),{enabled:()=>tab.value==='aliases'})
function refresh(){
  if(tab.value==='arrivals')arrivals.refresh()
  if(tab.value==='packages')media.refresh()
  if(tab.value==='aliases')aliases.refresh()
}
function done(area:string,key:string){
  action.value=''
  reference.value=machine.value=date.value=''
  tab.value=area
  if(area==='packages')folder.value=key
  if(area==='arrivals')id.value=key
  refresh()
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>独立机交接</h1><p>{{storeShort(shop)}}　/　总台收件 · 专柜营业机</p></div>
      <div class="actions">
        <button class="btn" @click="action='alias'"><Plus :size="16"/>柜号对照</button>
        <button class="btn" @click="action='compose'"><BookOpenCheck :size="16"/>合卷</button>
        <button class="btn-primary" @click="action='receive'"><Upload :size="16"/>接收文件</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="tab==='arrivals'" @click="tab='arrivals'">机台日报</button>
        <button :aria-pressed="tab==='packages'" @click="tab='packages'">往来卷册</button>
        <button :aria-pressed="tab==='aliases'" @click="tab='aliases';reference=''">柜号对照</button>
      </nav>
      <div class="tools">
        <input v-model.trim="machine" aria-label="机台" placeholder="机台">
        <input v-model.trim="reference" aria-label="原号" :placeholder="tab==='aliases'?'打印柜号':'原交接单号'">
        <label class="row-tight" v-if="tab!=='aliases'">营业日 <input type="date" v-model="date"></label>
        <button class="btn-link" @click="reference=machine=date=''">重置</button>
        <button class="btn-link" @click="refresh">刷新</button>
      </div>
      <RecordSet v-if="tab==='arrivals'" :source="arrivals" label="暂无符合条件的机台日报" hint="接收 DPS 日报或 DPB 卷册后在此核对。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>机台 / 原交接号</th><th>营业日</th><th>到件时间</th><th class="num">柜数</th><th class="num">净额</th>
              <th>签收</th><th>转记日报</th><th></th></tr></thead>
            <tbody><tr v-for="a in items" :key="a.id">
              <td><button class="btn-link" @click="id=a.id">{{a.machine}} · {{a.reference}}</button><p class="subtle mono">{{a.id}}</p></td>
              <td>{{a.business_date}}</td><td>{{stamp(a.arrived)}}</td><td class="num">{{a.rows}}</td>
              <td class="num">{{money(a.total,currency)}}</td><td><StateTag :value="a.status" :terms="desks"/></td>
              <td><button class="stub-number" v-if="a.folio" @click="jump.move('/hq/daily',{id:a.folio})">{{a.folio}}</button></td>
              <td><button class="btn-link" @click="id=a.id">核对</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else-if="tab==='packages'" :source="media" label="暂无卷册">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>卷册</th><th>机台</th><th>收发</th><th>营业日</th><th class="num">件数</th><th class="num">净额</th><th>状态</th><th></th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td>{{r.reference}}<p class="mono subtle">{{r.id}}</p></td><td>{{r.machine}}</td>
              <td>{{r.direction==='arrival'?'收卷':'发出'}}</td><td>{{r.source_date}}</td><td class="num">{{r.sheets}}</td>
              <td class="num">{{money(r.net,currency)}}</td><td><StateTag :value="r.status" :terms="desks"/></td>
              <td><button class="btn-link" @click="folder=r.id">查卷</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else :source="aliases" label="尚未登记柜号对照">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>机台</th><th>打印号</th><th>铺位</th><th>柜名</th><th>启用期</th><th>经办</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td>{{r.terminal==='*'?'通用':r.terminal}}</td><td>{{r.printed}}</td><td>{{r.unit}}</td>
              <td><button class="btn-link" @click="jump.move('/hq/floor',{id:r.lease})">{{r.trade_name}}</button></td>
              <td>{{period(r.starts,r.ends)}}</td><td>{{r.operator}}</td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <ExchangeForm v-if="action" :action="action" :initial="machine" @close="action=''" @done="done"/>
    <VolumeDrawer v-if="folder" :id="folder" @open="id=$event" @changed="refresh" @close="folder='';jump.consume('volume')"/>
    <ArrivalDrawer v-if="id" :id="id" @changed="refresh" @close="id='';jump.consume('id')"/>
  </section>
</template>
