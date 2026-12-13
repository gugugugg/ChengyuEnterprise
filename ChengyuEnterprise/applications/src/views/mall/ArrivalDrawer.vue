<script setup lang="ts">
import { computed, ref } from 'vue'
import { Download } from 'lucide-vue-next'
import { current, read, issue } from '@/core/district'
import { decisions, desks, fields, saveCopy, type Entry, type Report, type Scan } from '@/core/concourse'
import { type Lease } from '@/core/mall'
import { useList, useRead } from '@/core/lists'
import { currency } from '@/core/station'
import { money, stamp } from '@/core/format'
import { useAction, notify } from '@/core/notices'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import AsyncState from '@/shared/AsyncState.vue'
import SlipData from '@/shared/SlipData.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const jump=useJump()
const path='mall/arrivals/'+props.id
const {data:r,loading,error,refresh}=useRead<Report>(path,current())
const {perform,working,reason}=useAction()
const selected=ref<Entry>()
const action=ref('')
const original=ref('')
const choice=ref('')
const lease=ref('')
const memo=ref('')
const fresh=ref<Scan>()
const active=computed(()=>r.value?.status==='review')
const list=useList<Lease>('mall/leases',current(),{enabled:()=>!!selected.value&&active.value,size:100})
function show(row:Entry) {
  choice.value=row.decision||'query'
  lease.value=row.lease||''
  memo.value=row.response||''
  selected.value=row
}
function recalculate(){
  perform(async()=>{fresh.value=await read<Scan>(path+'/refresh')},true)
}
function save(){
  perform(async()=>{
    const line=selected.value!.line
    const item={line,decision:choice.value,lease:lease.value||undefined,memo:memo.value}
    r.value=await issue<Report>(path+'/lines',{items:[item]})
    notify('已记录第 '+line+' 行',decisions[choice.value])
    selected.value=undefined
  },true)
}
function sign(note:string){
  perform(async()=>{
    const doc=await issue<Report>(path+'/sign',{action:action.value,memo:note,original:original.value||undefined})
    r.value=doc
    emit('changed')
    notify(desks[doc.status][0],doc.folio||doc.id)
    action.value=''
  },true)
}
</script>

<template>
  <Modal drawer :title="r?r.machine+' · '+r.reference:'机台收件'" :subtitle="id" size="xl"
    :error="selected||action?'':reason" :pending="working" @close="emit('close')">
    <AsyncState :error="error" :loading="loading" @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="r.status" :terms="desks"/>
            {{r.business_date}}　·　{{r.name}}　·　{{r.encoding}}
          </div>
          <button class="btn" @click="perform(()=>saveCopy(path))"><Download :size="16"/>取原件</button>
        </div>
        <dl class="paper-band dark">
          <div><dt>营业额</dt><dd>{{money(r.total,currency,true)}}</dd></div>
          <div><dt>交接项目</dt><dd>{{r.rows}} <span>行</span></dd></div>
          <div><dt>未登记</dt><dd>{{r.pending}} <span>行</span></dd></div>
          <div><dt>接账</dt><dd>{{r.items.filter(e=>e.decision==='accept').length}} <span>行</span></dd></div>
        </dl>
        <div class="surface">
          <div class="section-heading"><h3>逐柜办理</h3><button class="btn-link" @click="recalculate">按现行对照复查</button></div>
          <div class="grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>打印柜号</th><th>到件时</th><th>登记合同</th><th class="num">净额</th><th class="num">货款</th>
                <th>处理</th><th v-if="fresh">复查柜组</th><th></th></tr></thead>
              <tbody>
                <tr v-for="a in r.items" :key="a.line">
                  <td>{{a.cabinet}}</td><td><StateTag :value="a.difference.state" :terms="desks"/></td>
                  <td>{{a.mapped||'—'}}</td><td class="num">{{money(a.difference.origin.net,currency)}}</td>
                  <td class="num">{{money(a.difference.origin.payable,currency)}}</td><td>{{a.decision?decisions[a.decision]:'待处理'}}</td>
                  <td v-if="fresh">{{fresh.items.find(v=>v.line===a.line)?.lease||'—'}}</td>
                  <td><button class="btn-link" @click="show(a)">{{active?'处理':'核对'}}</button></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <dl class="slip-rows">
          <dt>接收</dt><dd>{{stamp(r.arrived)}}　{{r.operator}}</dd>
          <dt>签回</dt><dd>{{r.signer||'—'}}　{{r.note}}</dd>
        </dl>
        <p class="gloss">只核对的行沿用本店收银记录，选择接账后会出具独立机日报。</p>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="active">
        <button class="btn" @click="action='return'">退件</button>
        <button class="btn-primary" @click="action='approve'">确认签收</button>
      </template>
      <button class="btn-primary" v-if="r?.folio" @click="jump.move('/hq/daily',{id:r.folio})">查日报 {{r.folio}}</button>
    </template>
  </Modal>
  <Modal v-if="selected" :title="'第 '+selected.line+' 行 · '+selected.cabinet" :subtitle="r?.reference"
      :submit="active?'登记意见':''" :error="reason||list.error.value" :pending="working"
      @submit="save" @close="selected=undefined;reason=''">
    <div class="stack">
      <dl class="slip-rows">
        <dt>销售 / 退货</dt>
        <dd>{{money(selected.difference.origin.sales,currency,true)}} / {{money(selected.difference.origin.refunds,currency,true)}}</dd>
        <dt>扣点 / 留存</dt>
        <dd>{{money(selected.difference.origin.commission,currency,true)}} / {{money(selected.difference.origin.retention,currency,true)}}</dd>
        <dt>原柜号映射</dt><dd>{{selected.difference.lease||'—'}}</dd>
      </dl>
      <SlipData :data="selected.difference.differences" :fields="fields"/>
      <template v-if="active">
        <label class="field"><span>按经营柜认领</span><select v-model="lease">
          <option value="">未选</option>
          <option v-for="l in list.items.value" :key="l.id" :value="l.id">{{l.trade_name}} · {{l.external_code}} · {{l.id}}</option>
        </select></label>
        <label class="field"><span>处置</span><select v-model="choice">
          <option v-for="(label,key) in decisions" :key="key" :value="key">{{label}}</option>
        </select></label>
        <label class="field"><span>说明</span><input v-model.trim="memo"></label>
      </template>
      <p v-else>{{selected.operator}}　{{decisions[choice]}}　{{memo}}</p>
    </div>
  </Modal>
  <OfficeNote v-if="action" :title="action==='approve'?'交接单签收':'退回交接单'" :subtitle="id"
    :pending="working" :error="reason" @close="action='';reason=''" @save="sign">
    <label class="field" v-if="action==='approve'"><span>被替换的原日报号</span><input v-model.trim="original" placeholder="正常签收留空"></label>
  </OfficeNote>
</template>
