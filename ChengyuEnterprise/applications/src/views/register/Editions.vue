<script setup lang="ts">
import { ref } from 'vue'
import { BookOpenCheck, Mail, Plus, RefreshCw } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { subjects } from '@/core/register'
import { stages, deskTitle, type Desk, type Packet, type Dispatch } from '@/core/editions'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { notify, useAction } from '@/core/notices'
import { today, shop, storeShort } from '@/core/station'
import { numeric, stamp } from '@/core/format'
import OfficeNote from '@/shared/OfficeNote.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DeskOrder from './DeskOrder.vue'
import DeskLedger from './DeskLedger.vue'
import PackDrawer from './PackDrawer.vue'
import LocalShelf from './LocalShelf.vue'

const jump=useJump()
const code=ref(jump.read('code'))
const panel=ref(code.value?'cards':'desks')
const family=ref(jump.read('family')||'item')
const desk=ref(jump.read('desk',code.value?'front':''))
const id=ref(jump.read('id'))
const address=ref('')
const naming=ref(false)
const order=ref(false)
const withdraw=ref('')
const kind=ref('')
const state=ref('')
const {working,reason,perform}=useAction()
const to=current(()=>({family:family.value,desk:desk.value}))
const desks=useList<Desk>('editions/desks',to,{enabled:()=>panel.value==='desks'})
const mail=useList<Packet>('editions/packs',current(()=>({...to.value,kind:kind.value,state:state.value})),{
  enabled:()=>panel.value==='packs',
})
const outgoing=useList<Dispatch>('editions/outgoing',to,{enabled:()=>panel.value==='outgoing'})
const tabs:Record<string,string>={desks:'领用桌',packs:'门店收件',outgoing:'中心发件',cards:'在柜资料'}
const revision=ref(0)
function refresh(){
  if(panel.value==='desks')desks.refresh()
  if(panel.value==='packs')mail.refresh()
  if(panel.value==='outgoing')outgoing.refresh()
  if(panel.value==='cards')revision.value++
}
function ledger(value:string,subject:string){
  id.value=''
  address.value=value
  family.value=subject
}
function show(key:string){
  address.value=''
  id.value=key
}
function change(screen:string){
  if(screen==='cards'&&!desk.value)desk.value='front'
  panel.value=screen
}
function orderFor(value:string,registration=false){
  desk.value=value
  address.value=''
  naming.value=registration
  order.value=true
}
function receive(value:string,subject:string,key?:string){
  order.value=false
  desk.value=value
  family.value=subject
  state.value=kind.value=''
  panel.value=key?'packs':'desks'
  if(key)show(key)
  refresh()
}
function settle(){
  perform(async()=>{
    const r=await issue<{count:number}>('editions/receipts',{desk:desk.value||undefined,family:family.value})
    notify('已补寄 '+r.count+' 张回单',subjects[family.value]+' · '+(desk.value||'本店'))
    refresh()
  })
}
function recover(key:string){
  perform(async()=>{
    await issue('editions/outgoing/'+key+'/recover')
    notify('已补登记收件',key)
    show(key)
    refresh()
  })
}
function retract(comment:string){
  perform(async()=>{
    await issue('editions/outgoing/'+withdraw.value+'/withdraw',{reason:comment})
    notify('已撤回资料',withdraw.value)
    withdraw.value=''
    refresh()
  },true)
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>柜组领册</h1><p>{{storeShort(shop)}}　/　{{today}}　·　收件与装订</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" :disabled="working" @click="settle"><Mail :size="16"/>补寄回单</button>
        <button class="btn" @click="orderFor(desk,true)"><Plus :size="16"/>登记领用桌</button>
        <button class="btn-primary" @click="orderFor(desk)"><BookOpenCheck :size="16"/>领取资料</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(name,k) in tabs" :key="k" :aria-pressed="panel===k" @click="change(k)">{{name}}</button>
      </nav>
      <div class="tools">
        <select v-model="family" aria-label="资料类别"><option v-for="(name,k) in subjects" :key="k" :value="k">{{name}}</option></select>
        <input v-model.trim="desk" aria-label="桌号" :placeholder="panel==='cards'?'前台 front':'全部桌号'">
        <template v-if="panel==='packs'">
          <select aria-label="领用方式" v-model="kind"><option value="">全部领用方式</option><option value="full">整册</option><option value="delta">续页</option></select>
          <select aria-label="收件情况" v-model="state"><option value="">全部状态</option>
            <option v-for="k in ['waiting','collecting','collected','installed','declined']" :key="k" :value="k">{{stages[k][0]}}</option>
          </select>
        </template>
        <button class="btn-link" @click="desk=panel==='cards'?'front':'';kind=state=code=''">重置</button>
      </div>
      <RecordSet v-if="panel==='desks'" :source="desks" label="还没有匹配的领用桌" hint="首次领取时可以同时登记桌号和资料类别。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>领用桌</th><th>状态</th><th>最新流水</th><th>上次领册</th><th>装订时间</th><th>经手人</th><th></th></tr></thead>
            <tbody><tr v-for="d in items" :key="d.desk+d.family">
              <td><button class="btn-link" @click="ledger(d.desk,d.family)">{{d.title}}</button><p class="subtle">{{deskTitle(d.desk)}}</p></td>
              <td><StateTag :terms="stages" :value="d.state"/></td><td>{{d.last_release}}</td>
              <td><button v-if="d.last_packet" class="stub-number" @click="show(d.last_packet)">{{d.last_packet}}</button><span v-else>—</span></td>
              <td>{{stamp(d.installed)}}</td><td>{{d.operator}}</td>
              <td><button class="btn-link" @click="ledger(d.desk,d.family)">领用簿</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else-if="panel==='packs'" :source="mail" label="未找到领册记录">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>领册</th><th>桌号</th><th>方式</th><th>至流水</th><th>卷数</th><th>收件</th><th>回单</th><th></th></tr></thead>
            <tbody><tr v-for="p in items" :key="p.id">
              <td><button class="btn-link" @click="show(p.id)">{{p.title}}</button><p class="subtle mono">{{p.id}}</p></td>
              <td>{{p.desk}}</td><td>{{p.kind==='full'?'整册':'续页'}}</td><td>{{p.high_mark}}</td><td>{{numeric(p.parts)}}</td>
              <td><StateTag :value="p.state" :terms="stages"/></td>
              <td>{{p.receipt||'—'}}<p v-if="p.receipt" class="subtle">{{p.ack_at?stamp(p.ack_at):'待寄'}}</p></td>
              <td><button class="btn-link" @click="show(p.id)">查办</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else-if="panel==='outgoing'" :source="outgoing" label="中心还没有相应发件">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>中心发件</th><th>桌号</th><th>至流水</th><th>条目</th><th>签收</th><th>回单</th><th></th></tr></thead>
            <tbody><tr v-for="p in items" :key="p.id">
              <td>{{p.title}}<p class="subtle mono">{{p.id}}</p></td><td>{{p.desk}}</td><td>{{p.high_mark}}</td>
              <td>{{numeric(p.entries)}}</td><td><StateTag :value="p.state" :terms="stages"/></td><td>{{p.receipt_no||'—'}}</td>
              <td><div class="actions" v-if="['ready','delivered'].includes(p.state)">
                <button class="btn-link" @click="recover(p.id)">补登记</button>
                <button class="btn-link" @click="reason='';withdraw=p.id">撤回</button>
              </div></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <LocalShelf v-else :key="revision" :family="family" :desk="desk||'front'" :initial="code" @pack="show"/>
    </div>
    <DeskOrder v-if="order" :desk="desk" :family="family" :register="naming" @close="order=false" @done="receive"/>
    <DeskLedger v-if="address" :desk="address" :family="family" @close="address=''" @pack="show" @changed="refresh"
      @order="orderFor(address)" @cards="desk=address;address='';change('cards')"/>
    <PackDrawer v-if="id" :id="id" @close="id='';jump.consume('id')" @changed="refresh" @desk="ledger"/>
    <OfficeNote v-if="withdraw" title="撤回发件" :subtitle="withdraw" prompt="撤回事由" :pending="working"
      :error="reason" danger @save="retract" @close="withdraw=''"/>
  </section>
</template>
