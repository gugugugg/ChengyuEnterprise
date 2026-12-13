<script setup lang="ts">
import { ref } from 'vue'
import { Download } from 'lucide-vue-next'
import { current, read, issue, deliver } from '@/core/district'
import { dailyState, equipment, type Teller, type Summary, type Review } from '@/core/mall'
import { money, qty, stamp, signedMoney } from '@/core/format'
import { today, currency } from '@/core/station'
import { useRead, useList } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { useJump } from '@/core/params'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import SlipData from '@/shared/SlipData.vue'
import SaleReceipt from './SaleReceipt.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];open:[id:string]}>()
const jump=useJump()
const path='mall/folios/'+props.id
const tab=ref('rows')
const sku=ref('')
const counter=ref('')
const ticket=ref('')
const action=ref('')
const date=ref('')
const query=ref('')
const {data:r,error,loading,refresh}=useRead<Summary>(path,current())
const check=useRead<Review>(path+'/check',current(),()=>tab.value==='check')
const lines=useList<Teller>(path+'/lines',current(()=>({
  sku:sku.value,counter:counter.value,ticket:query.value,
})),{enabled:()=>tab.value==='lines',size:15})
const names:Record<string,string>={approve:'签回日报',return:'退回修改',withdraw:'冲销日报'}
const {working,reason,perform}=useAction()
function review(k:string) {
  action.value=k
  date.value=k==='withdraw'?today.value:r.value!.business_date
}
function sign(memo:string) {
  perform(async()=>{
    const url=path+(action.value==='withdraw'?'/withdraw':'/review')
    await issue(url,{action:action.value,memo,posting_date:date.value})
    notify(names[action.value]+'完成',props.id)
    action.value=''
    emit('changed')
    await refresh()
    if(tab.value==='check')check.refresh()
  },true)
}
function download(){
  perform(async()=>{
    const file=await read<{content:string;name:string}>(path+'/download')
    deliver({...file,mime:'application/octet-stream'})
    notify('已取日报原件',file.name)
  },true)
}
function open(id:string) {
  ticket.value=''
  if(id!==props.id)emit('open',id)
}
</script>

<template>
  <Modal :title="r?.title||'联营日报'" :subtitle="id" drawer size="xl" :pending="working"
    :error="action?'':reason" @close="emit('close')">
    <AsyncState :loading="loading&&!r" :error="error" @retry="refresh">
      <div v-if="r" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="r.status" :terms="dailyState"/>
            <span>{{r.business_date}}　·　{{equipment[r.edition]||r.edition}}　·　第 {{r.cycle}} 联</span>
          </div>
          <button class="btn" @click="download"><Download :size="16"/>取日报原件</button>
        </div>
        <dl class="paper-band dark">
          <div><dt>销售净额</dt><dd>{{money(r.totals.net,currency)}}</dd></div>
          <div><dt>扣点</dt><dd>{{money(r.totals.commission,currency)}}</dd></div>
          <div><dt>留存</dt><dd>{{money(r.totals.retention,currency)}}</dd></div>
          <div><dt>原机货款</dt><dd>{{money(r.totals.payable,currency)}}</dd></div>
        </dl>
        <nav class="tabs">
          <button :aria-pressed="tab==='rows'" @click="tab='rows'">逐柜签账</button>
          <button :aria-pressed="tab==='lines'" @click="tab='lines'">商品明细</button>
          <button :aria-pressed="tab==='check'" @click="tab='check'">合同复核</button>
        </nav>
        <template v-if="tab==='rows'">
          <div class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>柜组</th><th>合同</th><th class="num">小票</th><th class="num">销售</th><th class="num">退货</th>
                <th class="num">成本</th><th class="num">扣点</th><th class="num">留存</th><th class="num">货款</th></tr></thead>
              <tbody><tr v-for="e in r.rows" :key="e.seq">
                <td><button class="btn-link" @click="counter=e.counter;tab='lines'">{{e.trade_name}}</button><p class="subtle">{{e.counter}}</p></td>
                <td><button class="stub-number" @click="jump.move('/hq/floor',{id:e.lease})">{{e.contract}}</button></td>
                <td class="num">{{e.tickets}}</td><td class="num">{{money(e.sales,currency)}}</td><td class="num">{{money(e.refunds,currency)}}</td>
                <td class="num">{{money(e.cost,currency)}}</td><td class="num">{{money(e.commission,currency)}}</td>
                <td class="num">{{money(e.retention,currency)}}</td><td class="num">{{money(e.payable,currency)}}</td>
              </tr></tbody>
            </table>
          </div>
          <dl class="slip-rows">
            <dt>编制</dt><dd>{{r.creator}}　{{stamp(r.created)}}　{{r.notes}}</dd>
            <dt>签回</dt><dd>{{r.signer||'—'}}　{{stamp(r.decided)}}　{{r.response}}</dd>
            <template v-if="r.original"><dt>原单</dt><dd><button class="stub-number" @click="open(r.original)">{{r.original}}</button></dd></template>
            <template v-if="r.vouchers.length"><dt>凭证</dt><dd>{{r.vouchers.join('、')}}</dd></template>
          </dl>
        </template>
        <div class="surface" v-if="tab==='lines'">
          <div class="tools">
            <input v-model.trim="counter" aria-label="柜号" placeholder="柜号">
            <input v-model.trim="sku" aria-label="货号" placeholder="货号">
            <input v-model.trim="query" aria-label="收银单号" placeholder="收银单号">
            <button class="btn-link" @click="counter=sku=query=''">重置</button>
          </div>
          <RecordSet :source="lines" compact label="无匹配的收银明细">
            <template #default="{items}">
              <table class="grid-table small">
                <thead><tr><th>成交 / 退款</th><th>柜号</th><th>品项</th><th class="num">数量</th><th class="num">净额</th>
                  <th class="num">成本</th><th class="num">税额</th></tr></thead>
                <tbody><tr v-for="(s,i) in items" :key="i">
                  <td><button class="stub-number" @click="ticket=s.original">{{s.ticket}}</button><p class="subtle">{{stamp(s.at)}}</p></td>
                  <td>{{s.counter}}</td><td>{{s.description}}<p class="subtle">{{s.sku}}</p></td>
                  <td class="num">{{qty(s.qty_milli)}}</td><td class="num">{{money(s.net,currency)}}</td>
                  <td class="num">{{money(s.cost,currency)}}</td><td class="num">{{money(s.tax,currency)}}</td>
                </tr></tbody>
              </table>
            </template>
          </RecordSet>
        </div>
        <AsyncState v-if="tab==='check'" :loading="check.loading.value" :error="check.error.value" @retry="check.refresh">
          <div v-if="check.data.value" class="stack">
            <div class="row-between wrap">
              <span>按合同签账　<strong>{{money(check.data.value.totals.payable,currency,true)}}</strong></span>
              <span>差额　{{signedMoney(check.data.value.totals.difference,currency)}}</span>
              <span>其他签回记录　{{check.data.value.duplicates.length}}</span>
            </div>
            <div class="grid-wrap surface">
              <table class="grid-table small">
                <thead><tr><th>柜号</th><th>商品行</th><th class="num">合同扣点</th><th class="num">服务费</th>
                  <th class="num">留存</th><th class="num">货款</th><th class="num">原机货款</th><th class="num">差额</th></tr></thead>
                <tbody><tr v-for="s in check.data.value.lines" :key="s.row">
                  <td>{{s.counter}}</td><td>{{check.data.value.detail.find(d=>d.row===s.row)?.agrees?'相符':'待查'}}</td>
                  <td class="num">{{money(s.estimate.fee,currency)}}</td><td class="num">{{money(s.estimate.service,currency)}}</td>
                  <td class="num">{{money(s.estimate.retention,currency)}}</td><td class="num">{{money(s.estimate.payable,currency)}}</td>
                  <td class="num">{{money(s.reported,currency)}}</td><td class="num">{{signedMoney(s.difference.payable,currency)}}</td>
                </tr></tbody>
              </table>
            </div>
            <SlipData v-if="check.data.value.duplicates.length" :data="{duplicates:check.data.value.duplicates}"
              :fields="{duplicates:'已签件',folio:'日报',counter:'柜号',lease:'经营登记'}"/>
          </div>
        </AsyncState>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r?.status==='pending'">
        <button class="btn" @click="review('return')">退回修改</button>
        <button class="btn-primary" @click="review('approve')">签回日报</button>
      </template>
      <template v-else-if="r?.status==='approved'">
        <button class="btn-link" @click="review('withdraw')">冲销日报</button><span class="grow"></span>
        <button class="btn-primary" @click="jump.move('/hq/counter-pay',{source:id})">查应付</button>
      </template>
    </template>
  </Modal>
  <OfficeNote v-if="action" :title="names[action]" :subtitle="id" :pending="working" :error="reason" :danger="action==='withdraw'"
    @close="action='';reason=''" @save="sign">
    <label class="field" v-if="action!=='return'"><span>入账日期</span><input type="date" v-model="date" required></label>
  </OfficeNote>
  <SaleReceipt v-if="ticket" :initial="ticket" @close="ticket=''" @show="open"/>
</template>
