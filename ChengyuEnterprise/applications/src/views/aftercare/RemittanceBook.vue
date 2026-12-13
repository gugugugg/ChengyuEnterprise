<script setup lang="ts">
import { computed, ref } from 'vue'
import { Send } from 'lucide-vue-next'
import { current, shortName, issue } from '@/core/district'
import { type ReceiptRow, type Mail, serialStates, type Delivery } from '@/core/aftercare'
import { currency, online, today, workstation } from '@/core/station'
import { stamp, money } from '@/core/format'
import { payments } from '@/core/labels'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { notify, useAction } from '@/core/notices'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'

defineEmits<{open:[id:string]}>()
interface Totals {
  documents:number;authorized:number;paid:number;tenders:number;trial:number;unsent:number;posted:number
}
const {perform,working}=useAction()
const jump=useJump()
const page=ref('cash')
const from=ref(today.value)
const to=ref(today.value)
const kind=ref('')
const pending=ref(false)
const refno=ref('')
const counter=useList<ReceiptRow>('agency/reconciliation',current(()=>({
  from:from.value,to:to.value,pending:pending.value?1:undefined,
})),{enabled:()=>page.value==='cash'})
const summary=computed(()=>(counter.data.value as {totals?:Totals})?.totals)
const bag=useList<Mail>('agency/mail',current(()=>({
  kind:kind.value,number:refno.value,waiting:pending.value?1:undefined,
})),{enabled:()=>page.value==='letters'})
function reload() {
  return page.value==='cash'?counter.refresh():bag.refresh()
}
function deliver(id?:string) {
  perform(async()=>{
    if (id) {
      const result=await issue<Mail>('agency/mail/'+id+'/deliver')
      if (result.status==='sent') notify('已送达',result.reference)
      else notify('本次未送达',result.comments,'notice')
    } else {
      const result=await issue<Delivery>('agency/dispatch',{kind:kind.value})
      notify('批量递送完成','送达 '+result.count+' 份，退回 '+result.returned+' 份')
    }
    await reload()
  })
}
function detail(id:string) {
  refno.value=id
  kind.value='refund'
  page.value='letters'
}
defineExpose({reload})
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="page==='cash'" @click="page='cash'">本店付讫簿</button>
      <button :aria-pressed="page==='letters'" @click="page='letters'">递送箱</button>
    </div>
    <template v-if="page==='cash'">
      <input type="date" aria-label="实付首日" v-model="from">至
      <input type="date" aria-label="实付止日" v-model="to">
    </template>
    <template v-else>
      <select v-model="kind" aria-label="回单种类">
        <option value="">全部回单</option><option value="refund">退款</option><option value="settlement">垫付</option>
      </select>
      <input v-model.lazy.trim="refno" placeholder="申请号或清算单号">
      <button class="btn" v-if="refno" @click="refno=''">清除单号</button>
    </template>
    <label class="row-tight"><input type="checkbox" v-model="pending">只看未送达</label>
    <button v-if="page==='letters'&&!refno" class="btn-primary" :disabled="working||!online" @click="deliver()">
      <Send :size="15"/>递送{{kind==='refund'?'退款联':kind==='settlement'?'垫付联':'全部待发件'}}
    </button>
  </div>
  <template v-if="page==='cash'">
    <dl v-if="summary" class="paper-band">
      <div><dt>实付单 / 未送达</dt><dd>{{summary.documents}}<span>/ {{summary.unsent}}</span></dd></div>
      <div><dt>回执</dt><dd>{{money(summary.authorized,currency,true)}}</dd></div>
      <div><dt>退款金额</dt><dd>{{money(summary.paid,currency,true)}}</dd></div>
      <div><dt>渠道实付</dt><dd>{{money(summary.tenders,currency,true)}}</dd></div>
      <div><dt>借贷差额</dt><dd :class="{warning:summary.trial}">{{money(summary.trial,currency)}}</dd></div>
    </dl>
    <RecordSet :source="counter" label="这段时间内没有实付">
      <template #default="{items}">
        <table class="grid-table">
          <thead><tr>
            <th>付款单</th><th>营业日 / 班次</th><th>原票</th><th>渠道</th>
            <th class="num">批准额</th><th class="num">实付额</th><th class="num">借贷差</th><th>凭证</th><th class="stick">递送</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td>
                <button class="stub-number" @click="$emit('open',r.id)">{{r.refund_id}}</button>
                <span class="aux mono">{{r.id}}</span>
              </td>
              <td>{{r.business_date}}<span class="aux mono">{{r.shift_id}}</span></td>
              <td class="nowrap">{{shortName(r.original)}}<span class="aux mono">{{r.ticket}}</span></td>
              <td class="nowrap">{{payments[r.method]||r.method}}</td>
              <td class="num">{{money(r.face,currency)}}</td>
              <td class="num" :class="{warning:r.face!==r.actual}">{{money(r.actual,currency)}}</td>
              <td class="num" :class="{warning:r.gap}">{{money(r.gap,currency)}}</td>
              <td><StateTag :value="r.posting"/><span class="aux mono">{{r.voucher}}</span></td>
              <td class="stick"><button class="btn-link" @click="detail(r.id)">{{r.transmitted?'已送达':'待发'}}</button></td>
            </tr>
          </tbody>
        </table>
      </template>
    </RecordSet>
  </template>
  <RecordSet v-else :source="bag" label="没有相应的付款联">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr>
          <th>递送联</th><th>业务编号</th><th class="num">金额</th><th>经办人</th>
          <th>状态</th><th class="num">次数</th><th>结果</th><th class="stick">操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="r in items" :key="r.id">
            <td>{{r.kind==='refund'?'退款':'垫付清算'}}<span class="aux mono">{{r.id}}</span></td>
            <td>
              <button v-if="r.kind==='refund'" class="stub-number" @click="$emit('open',r.number)">{{r.number}}</button>
              <button v-else-if="workstation.role==='hq'" class="stub-number" @click="jump.move('/hq/advances',{id:r.number})">{{r.number}}</button>
              <span class="mono" v-else>{{r.number}}</span>
              <span class="aux mono">{{r.reference}}</span>
            </td>
            <td class="num">{{money(r.amount,currency,true)}}</td>
            <td class="nowrap">{{r.operator}}<span class="aux">{{stamp(r.created_at)}}</span></td>
            <td><StateTag :value="r.status" :terms="serialStates"/></td>
            <td class="num">{{r.sends}}</td>
            <td>{{r.comments||stamp(r.sent_at)}}</td>
            <td class="stick">
              <button class="btn btn-small" :disabled="!online||working||r.status==='sent'" @click="deliver(r.id)">发送</button>
            </td>
          </tr>
        </tbody>
      </table>
    </template>
  </RecordSet>
</template>
