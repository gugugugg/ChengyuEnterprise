<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, Banknote, Inbox, PackageOpen } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { shopId, online, refreshStatus } from '@/core/station'
import { actions, dispositions, marks, stages, payable, options, serialStates,
  type Application, type Action, type Remittance } from '@/core/aftercare'
import { steps, type Inspection, type Parcel } from '@/core/parcel'
import { money, qty, stamp } from '@/core/format'
import { payments } from '@/core/labels'
import { useAction, notify } from '@/core/notices'
import { useJump } from '@/core/params'
import { useList, useRead } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import LogSteps from '@/shared/LogSteps.vue'
import Payment from './Payment.vue'
import Trace from './Trace.vue'
import ReceiveParcel from './ReceiveParcel.vue'

const props=defineProps<{code:string;local:boolean;regional:boolean}>()
const emit=defineEmits<{close:[];changed:[];origin:[ticket:string]}>()
const jump=useJump()
const base=computed(()=>'agency/requests/'+props.code)
const {data:form,error,loading,refresh}=useRead<Application>(base,current(()=>({copy:props.local?1:undefined})))
const own=computed(()=>form.value?.outlet===shopId.value)
const inspections=useList<Inspection>('agency/inspections',current(()=>({document:props.code})),{enabled:own})
const panel=ref('body')
const {perform,reason,working}=useAction()
const action=ref<Action>()
const reviewUser=ref('')
const days=ref(1)
const collecting=ref(false)
const paying=ref(false)
const paid=ref<Remittance>()
const canPay=computed(()=>own.value&&form.value&&payable(form.value.state))
const choices=computed(()=>form.value&&online.value&&!props.local
  ?options(form.value.state,own.value,props.regional):[])
const events=computed(()=>[...(form.value?.history||[])].reverse().map(h=>({
  what:(marks[h.action_code]||h.action_code)+' · '+(stages[h.resulting]?.[0]||h.resulting),
  who:shortName(h.store_id)+' · '+h.operator, when:h.recorded, note:h.title,
})))
function decide(value:Action) {
  reviewUser.value=form.value?.assignee||''
  days.value=1
  reason.value=''
  action.value=value
}
function update() {
  emit('changed')
  return Promise.all([refresh(),inspections.refresh()])
}
function review(memo:string) {
  perform(async()=>{
    const result=await issue<Application>(base.value+'/review',{
      action:action.value,memo,assignee:action.value==='assign'?reviewUser.value:undefined,
      days:action.value==='extend'?days.value:undefined,
    })
    action.value=undefined
    notify('已记录审批意见',stages[result.state]?.[0])
    await update()
  },true)
}
function receive() {
  perform(async()=>{
    const result=await issue<Application>(base.value+'/receive')
    notify('已领取最新回执',stages[result.state]?.[0])
    await update()
  })
}
function received(item:Parcel) {
  collecting.value=false
  notify('可交仓内验退',item.id)
  panel.value='body'
  update()
}
async function settled(item:Remittance) {
  paying.value=false
  paid.value=item
  notify('付款已登记',item.refund.id)
  panel.value='body'
  await update()
  await refreshStatus()
}
</script>

<template>
  <Modal title="联合退货申请" :subtitle="code" size="xl" drawer @close="emit('close')">
    <AsyncState :error="error" :loading="loading&&!form" @retry="refresh">
      <div v-if="form" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :terms="stages" :value="form.state"/>
            <strong>{{shortName(form.sale_store)}}</strong><ArrowRight :size="16"/><strong>{{shortName(form.outlet)}}</strong>
          </div>
          <span class="gloss">{{form.checked_at?'留存联 · '+stamp(form.checked_at):'申请于 '+stamp(form.created_at)}}</span>
        </div>
        <div v-if="paid" class="attention-line">
          实付 {{money(paid.refund.amount,form.currency,true)}}，退款号 {{paid.refund.id}}，递送联 {{paid.dispatch}}。
          <StateTag :terms="serialStates" :value="paid.delivery"/>
        </div>
        <dl class="paper-band surface">
          <div><dt>核退金额 · {{form.currency}}</dt><dd>{{money(form.amount,form.currency,true)}}</dd></div>
          <div><dt>内含税</dt><dd>{{money(form.tax,form.currency)}}</dd></div>
          <div><dt>商品行</dt><dd>{{form.lines.length}}</dd></div>
          <div><dt>已付</dt><dd class="success">{{money(form.paid_amount??paid?.refund.amount,form.currency,true)}}</dd></div>
        </dl>
        <nav class="tabs">
          <button :aria-pressed="panel==='body'" @click="panel='body'">申请与回执</button>
          <button :aria-pressed="panel==='log'" @click="panel='log'">办理记录 <span class="tally">{{events.length}}</span></button>
          <button :aria-pressed="panel==='proof'" @click="panel='proof'" :disabled="!online">全程查单</button>
        </nav>
        <template v-if="panel==='body'">
          <div class="split-fields">
            <dl class="slip-rows">
              <dt>销售原票</dt>
              <dd><button class="stub-number" @click="emit('origin',form.ticket)">{{form.ticket}}</button></dd>
              <dt>顾客</dt><dd>{{form.customer||'散客'}}　{{form.contact||form.member_id}}</dd>
              <dt>服务工单</dt><dd>{{form.local_case}}</dd>
              <dt>受理人</dt><dd>{{form.operator}} · {{form.business_day}}</dd>
              <dt>原因</dt><dd>{{form.reason}}</dd>
            </dl>
            <dl class="slip-rows">
              <dt>主办通知</dt>
              <dd>
                <button v-if="regional" class="stub-number" @click="jump.move('/hq/agency',{id:form.mandate})">{{form.mandate}}</button>
                <span v-else>{{form.mandate}}</span>
              </dd>
              <dt>有效至</dt><dd>{{stamp(form.expires_at)}}</dd>
              <dt>承办人</dt><dd>{{form.assignee||'待分配'}}</dd>
              <dt>核准人</dt><dd>{{form.reviewer||'—'}}　{{stamp(form.review_time)}}</dd>
              <dt>最近意见</dt><dd>{{form.comment_text||'—'}}</dd>
            </dl>
          </div>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr>
                <th>原行</th><th>商品</th><th>批号 / 收发单</th><th>去向</th>
                <th class="num">数量</th><th class="num">含税</th><th class="num">拟退金额</th>
              </tr></thead>
              <tbody>
                <tr v-for="r in form.lines" :key="r.line">
                  <td>{{r.original}}</td><td class="nowrap">{{r.article}}<span class="aux">{{r.sku}}</span></td>
                  <td class="mono">{{r.batch||'—'}}<span class="aux">{{r.movement}}</span></td>
                  <td><StateTag :value="r.disposition" :terms="dispositions"/></td>
                  <td class="num">{{qty(r.qty_milli)}} {{r.measure}}</td>
                  <td class="num">{{money(r.tax,form.currency)}}</td>
                  <td class="num">{{money(r.amount,form.currency)}}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <section v-if="own" class="surface">
            <header class="desk-title">
              <h3><PackageOpen :size="17"/>验退收件</h3>
              <button v-if="canPay" class="btn-link" @click="collecting=true">登记收件</button>
            </header>
            <AsyncState inline :loading="inspections.loading.value" :error="inspections.error.value"
               :empty="!inspections.total.value" label="没有单独登记的验退包裹" @retry="inspections.refresh">
              <div v-for="r of inspections.items.value" :key="r.id" class="body-line">
                <button class="stub-number" @click="jump.move('/warehouse/inspection',{id:r.id})">{{r.id}}</button>
                <span>{{r.clerk}} · {{stamp(r.receive_at)}}</span>
                <span>{{r.pieces}} 项</span><StateTag :value="r.state" :terms="steps"/>
              </div>
            </AsyncState>
          </section>
          <section class="surface">
            <header class="desk-title"><h3>退款渠道</h3><span class="mono">{{form.refund_no}}</span></header>
            <div v-for="r in form.payments" :key="r.position_no" class="body-line">
              <span>{{payments[r.method]||r.method}}　{{r.original}}</span>
              <span>拟退 {{money(r.proposed,form.currency,true)}}</span>
              <strong>已付 {{money(r.paid,form.currency,true)}}</strong>
            </div>
            <div class="body-line" v-if="form.voucher">
              <span>凭证 {{form.voucher}}</span><span class="gloss">{{stamp(form.paid_at)}}</span>
            </div>
          </section>
          <section v-if="form.settlements?.length" class="surface">
            <header class="desk-title"><h3>垫付清算</h3></header>
            <div class="body-line" v-for="s in form.settlements" :key="s.id">
              <button v-if="regional" class="stub-number" @click="jump.move('/hq/advances',{id:s.id})">{{s.id}}</button>
              <span class="mono" v-else>{{s.id}}</span>
              <span>手续费 {{money(s.commission,form.currency,true)}}</span>
              <strong>应拨 {{money(s.payable,form.currency,true)}}</strong>
            </div>
          </section>
        </template>
        <LogSteps v-else-if="panel==='log'" :events="events"/>
        <Trace v-else :code="code" :unit="form.currency"/>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="own&&online" class="btn" :disabled="working" @click="receive"><Inbox :size="15"/>领回执</button>
      <button v-for="k in choices" :key="k" :class="k==='approve'?'btn-primary':'btn'" @click="decide(k)">
        {{actions[k]}}
      </button>
      <button v-if="canPay" class="btn-primary" @click="paying=true"><Banknote :size="16"/>凭回执退款</button>
    </template>
  </Modal>
  <OfficeNote v-if="action" :title="actions[action]" :subtitle="code" :pending="working" :error="reason"
      :danger="action==='decline'||action==='withdraw'" :confirm="actions[action]" @close="action=undefined" @save="review">
    <label class="field" v-if="action==='assign'"><span>转给</span><input v-model.trim="reviewUser" required></label>
    <label class="field" v-if="action==='extend'"><span>续期天数</span><input type="number" min="1" v-model.number="days" required></label>
    <p v-if="action==='approve'&&form" class="attention-line">
      核准后将占用原票 {{money(form.amount,form.currency,true)}} 可退额，由{{shortName(form.outlet)}}实付。
    </p>
  </OfficeNote>
  <ReceiveParcel v-if="collecting" :code="code" @close="collecting=false" @received="received"/>
  <Payment v-if="paying&&form" :form="form" @close="paying=false" @paid="settled" />
</template>
