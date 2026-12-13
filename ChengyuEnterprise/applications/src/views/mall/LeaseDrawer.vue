<script setup lang="ts">
import { ref } from 'vue'
import { current, issue, read } from '@/core/district'
import { handovers, targets, period, progress, sqm, type Handover, type Assignment, type LeaseBook, type Contract } from '@/core/mall'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { notify, useAction } from '@/core/notices'
import { today } from '@/core/station'
import { percent } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import Assign from './Assign.vue'
import ContractDraft from './ContractDraft.vue'
import ContractSheet from './ContractSheet.vue'
import Deliver from './Handover.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const jump=useJump()
const path='mall/leases/'+props.id
const {working,reason,perform}=useAction()
const {data:r,loading,error,refresh}=useRead<LeaseBook>(path,current())
const tab=ref('contracts')
const sheet=ref('')
const revise=ref<Contract>()
const drafting=ref(false)
const handing=ref('')
const hand=ref('')
const start=ref(today.value)
const date=ref(today.value)
const assigning=ref(false)
const expire=ref<Assignment>()
const withdraw=ref(false)
function change() {
  refresh()
  emit('changed')
}
function review(action:string,memo?:string) {
  perform(async()=>{
    const value=await issue<LeaseBook>(path+'/review',{action,memo})
    notify(progress[value.status][0],value.trade_name)
    withdraw.value=false
    change()
  },true)
}
function draft(parent?:Contract){
  sheet.value=''
  revise.value=parent
  drafting.value=true
}
function created(item:Contract){
  drafting.value=false
  change()
  tab.value='contracts'
  sheet.value=item.id
}
function terms(){
  perform(async()=>{
    sheet.value=(await read<Contract>(path+'/terms',{date:date.value})).id
  },true)
}
function begin(kind:string){
  handing.value=kind
  start.value=kind==='enter'?r.value!.starts:today.value
}
function release(memo:string){
  perform(async()=>{
    const doc=await issue<Handover>(path+'/handovers',{effective:start.value,kind:handing.value,memo})
    handing.value=''
    tab.value='handover'
    change()
    hand.value=doc.id
  },true)
}
function scope(rule?:Assignment){
  expire.value=rule
  assigning.value=true
}
</script>

<template>
  <Modal :title="r?.trade_name||'经营登记'" :subtitle="id" drawer size="xl" :pending="working"
      :error="handing||withdraw?'':reason" @close="emit('close')">
    <AsyncState :loading="loading&&!r" :error="error" @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <div class="row-tight"><StateTag :value="r.status" :terms="progress"/>
            <span>{{r.floor}} · {{r.location}}　{{sqm(r.space)}} ㎡</span>
          </div>
          <button class="btn-link" @click="jump.move('/hq/merchants',{id:r.tenant})">{{r.legal}}</button>
        </div>
        <div class="split-fields">
          <dl class="slip-rows">
            <dt>经营期</dt><dd>{{period(r.starts,r.ends)}}</dd>
            <dt>柜号</dt><dd>{{r.external_code}}</dd>
            <dt>招商经手</dt><dd>{{r.handler}}</dd>
          </dl>
          <dl class="slip-rows">
            <dt>楼面负责人</dt><dd>{{r.line_leader}}</dd>
            <dt>商户</dt><dd>{{r.tenant}} · {{r.contact}}</dd>
            <dt>铺位总面积</dt><dd>{{sqm(r.total_area)}} ㎡</dd>
          </dl>
        </div>
        <p v-if="r.memo" class="gloss">{{r.memo}}</p>
        <nav class="tabs">
          <button :aria-pressed="tab==='contracts'" @click="tab='contracts'">联营合同</button>
          <button :aria-pressed="tab==='handover'" @click="tab='handover'">楼面点交</button>
          <button :aria-pressed="tab==='scope'" @click="tab='scope'">经营范围</button>
        </nav>
        <section class="surface" v-if="tab==='contracts'">
          <div class="tools">
            <input type="date" aria-label="执行日" v-model="date">
            <button class="btn" :disabled="working" @click="terms">查当日条款</button>
            <span class="grow"></span>
            <button class="btn" @click="draft()">拟定合约</button>
          </div>
          <div v-if="r.contracts.length" class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>合同号</th><th>版次</th><th>计费</th><th>有效期</th><th>签署人</th><th>状态</th><th></th></tr></thead>
              <tbody><tr v-for="doc in r.contracts" :key="doc.id">
                <td><button class="stub-number" @click="sheet=doc.id">{{doc.reference}}</button></td>
                <td>{{doc.revision}}</td><td>{{doc.plan}}</td><td>{{period(doc.starts,doc.ends)}}</td><td>{{doc.approved||'—'}}</td>
                <td><StateTag :value="doc.status" :terms="progress"/></td><td><button class="btn-link" @click="sheet=doc.id">查办</button></td>
              </tr></tbody>
            </table>
          </div>
          <p v-else class="body-line">尚未签约。铺位预留后登记合同及补充条款。</p>
        </section>
        <section v-if="tab==='handover'" class="surface">
          <div class="section-heading">
            <h3>点交记录</h3>
            <div class="actions" v-if="r.status==='operating'">
              <button class="btn" @click="begin('check')">中期点验</button>
              <button class="btn" @click="begin('leave')">申请离场</button>
            </div>
          </div>
          <div class="grid-wrap" v-if="r.handover.length">
            <table class="grid-table">
              <thead><tr><th>点交单</th><th>类别</th><th>执行日</th><th>交出</th><th>接收</th><th>状态</th><th></th></tr></thead>
              <tbody><tr v-for="doc in r.handover" :key="doc.id">
                <td class="mono">{{doc.id}}</td><td>{{handovers[doc.kind]}}</td><td>{{doc.effective}}</td>
                <td>{{doc.operator}}</td><td>{{doc.received||'—'}}</td><td><StateTag :value="doc.status" :terms="progress"/></td>
                <td><button class="btn-link" @click="hand=doc.id">点验</button></td>
              </tr></tbody>
            </table>
          </div>
          <p v-else class="body-line">尚未发起点交。</p>
        </section>
        <section v-if="tab==='scope'" class="surface">
          <div class="section-heading">
            <h3>成交归属</h3>
            <button class="btn" @click="scope()">登记经营范围</button>
          </div>
          <div class="grid-wrap" v-if="r.assignments.length">
            <table class="grid-table">
              <thead><tr><th>方式</th><th>认领</th><th>渠道</th><th>优先级</th><th>份额</th><th>有效期</th><th></th></tr></thead>
              <tbody><tr v-for="a in r.assignments" :key="a.id">
                <td>{{targets[a.kind]}}</td><td>{{a.value}}</td><td>{{a.source||'全部'}}</td><td>{{a.priority}}</td>
                <td>{{percent(a.share_bp)}}</td><td>{{period(a.effective,a.expires)}}</td>
                <td><button class="btn-link" @click="scope(a)">登记截止</button></td>
              </tr></tbody>
            </table>
          </div>
          <p class="body-line" v-else>还没有登记归属。</p>
        </section>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <button class="btn-link" v-if="['applied','reserved'].includes(r.status)" @click="withdraw=true">撤回申请</button>
        <span class="grow"></span>
        <button v-if="r.status==='applied'" class="btn-primary" @click="review('reserve')">预留铺位</button>
        <button v-else-if="r.status==='reserved'&&r.agreement" class="btn-primary" @click="begin('enter')">入场点交</button>
        <button v-else-if="['operating','leaving','ended'].includes(r.status)" class="btn-primary"
          @click="jump.move('/hq/daily',{lease:id})">查本柜营业</button>
      </template>
    </template>
  </Modal>
  <ContractDraft v-if="drafting&&r" :lease="r" :parent="revise" @close="drafting=false" @done="created"/>
  <ContractSheet v-if="sheet" :id="sheet" @close="sheet=''" @changed="change" @revise="draft"/>
  <Assign v-if="assigning&&r" :lease="r" :expire="expire" @close="assigning=false" @done="assigning=false;change()"/>
  <OfficeNote v-if="withdraw" title="撤回开柜申请" :subtitle="r?.trade_name" :pending="working" :error="reason" danger
    @close="withdraw=false;reason=''" @save="review('withdraw',$event)"/>
  <OfficeNote v-if="handing" :title="handovers[handing]" :subtitle="r?.trade_name" confirm="生成点交单"
      :pending="working" :error="reason" @save="release" @close="handing='';reason=''">
    <label class="field"><span>执行日</span><input type="date" v-model="start" required></label>
  </OfficeNote>
  <Deliver v-if="hand&&r" :id="hand" :title="r.trade_name" @close="hand=''" @changed="change"/>
</template>
