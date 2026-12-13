<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { chargeNames } from '@/core/mall'
import { progress, type Ledger, type Claim } from '@/core/bursar'
import { current, issue } from '@/core/district'
import { amountStep, fromMinor, money, shiftDays, stamp, toMinor } from '@/core/format'
import { currency, today } from '@/core/station'
import { useJump } from '@/core/params'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import ClaimSheet from './ClaimSheet.vue'

const props=defineProps<{id:string;asOf:string}>()
const emit=defineEmits<{close:[];changed:[];correct:[];book:[id:string];plan:[id:string]}>()
const jump=useJump()
const date=ref(props.asOf)
const path='mall/obligations/'+props.id
const {data:r,loading,error,refresh}=useRead<Ledger>(path,current(()=>({as_of:date.value})))
const payment=computed(()=>r.value?.payment)
const claim=ref('')
const holding=ref(false)
const dispute=ref(false)
const draft=reactive({category:'营业差异',amount:'',statement:'',owner:'',due:shiftDays(today.value,7),attachment:''})
const {perform,reason,working}=useAction()
function update(){
  refresh()
  emit('changed')
}
function hold(reason:string){
  perform(async()=>{
    const blocked=!r.value!.blocked
    await issue(path+'/hold',{blocked,reason})
    notify(blocked?'已暂缓支付':'已解除暂缓',props.id)
    holding.value=false
    update()
  },true)
}
function open(){
  draft.amount=fromMinor(payment.value?.available||payment.value?.remaining||r.value!.amount,currency.value)
  dispute.value=true
}
function apply(){
  perform(async()=>{
    const filed=await issue<Claim>(path+'/claims',{...draft,amount:toMinor(draft.amount,currency.value)})
    notify('已登记商户异议',filed.id)
    dispute.value=false
    claim.value=filed.id
    update()
  },true)
}
</script>

<template>
  <Modal title="商户应付" size="lg" :subtitle="id" drawer @close="emit('close')">
    <AsyncState :loading="loading&&!r" :error="error" @retry="refresh">
      <div v-if="r" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :terms="progress" :value="r.blocked?'held':r.status"/>{{chargeNames[r.kind]||r.kind}}
            <button class="btn-link" @click="jump.move('/hq/merchants',{id:r.tenant})">{{r.tenant}}</button>
          </div>
          <label class="field-inline">核算日期 <input type="date" v-model="date"></label>
        </div>
        <dl class="paper-band dark">
          <div><dt>原额 · {{currency}}</dt><dd>{{money(r.amount,currency)}}</dd></div>
          <div><dt>已付</dt><dd>{{money(payment?.paid,currency)}}</dd></div>
          <div><dt>受限</dt><dd>{{money(payment?.restricted,currency)}}</dd></div>
          <div><dt>可付</dt><dd>{{money(payment?.available,currency)}}</dd></div>
        </dl>
        <div v-if="payment" class="row-between wrap">
          <div class="row-tight"><StateTag :terms="progress" :value="payment.stage"/>
            到期 {{payment.maturity}}　待付 {{money(payment.remaining,currency,true)}}
          </div>
          <span v-if="payment.overdue" class="warning">逾期 {{payment.delay}} 天</span>
        </div>
        <p v-else class="hint-block">本日在结算簿中未列出这笔款项。</p>
        <dl class="detail-grid">
          <div><dt>营业日</dt><dd>{{r.issued}}</dd></div>
          <div><dt>挂账时间</dt><dd>{{stamp(r.posted)}}</dd></div>
          <div><dt>来源</dt><dd>
            <button v-if="r.origin==='folio'" class="stub-number" @click="jump.move('/hq/daily',{id:r.source})">{{r.source}}</button>
            <span v-else>{{r.source}}</span>
          </dd></div>
          <div><dt>凭证号</dt><dd class="mono">{{r.book||'—'}}</dd></div>
          <div><dt>专柜 / 合同</dt><dd>
            <button v-if="r.lease" class="btn-link" @click="jump.move('/hq/floor',{id:r.lease})">{{r.counter}} / {{r.contract}}</button>
            <span v-else>商户统账</span>
          </dd></div>
          <div><dt>立账时收款指示</dt><dd class="mono">{{r.account||'—'}}</dd></div>
          <div><dt>约定到期</dt><dd>{{r.due}}</dd></div>
          <div><dt>返还日</dt><dd>{{r.releases||'—'}}</dd></div>
          <div class="span-all"><dt>摘要</dt><dd>{{r.note||'—'}}</dd></div>
        </dl>
        <template v-if="r.offsets.length">
          <h3>往来抵扣</h3>
          <div class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>应付单</th><th>扣收单</th><th class="num">抵扣额</th></tr></thead>
              <tbody><tr v-for="(row,i) in r.offsets" :key="i">
                <td><button class="stub-number" @click="emit('book',row.credit)">{{row.credit}}</button></td>
                <td><button class="stub-number" @click="emit('book',row.debit)">{{row.debit}}</button></td>
                <td class="num">{{money(row.amount,currency)}}</td>
              </tr></tbody>
            </table>
          </div>
        </template>
        <template v-if="r.payments.length">
          <h3>已登回单</h3>
          <div class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>回单 / 日期</th><th>汇入行</th><th>收款指示</th><th class="num">金额</th></tr></thead>
              <tbody><tr v-for="p in r.payments" :key="p.ref">
                <td>{{p.ref}}<p class="subtle">{{p.at}}</p></td><td>{{p.bank}}</td><td>{{p.account}}</td>
                <td class="num">{{money(p.amount,currency)}}<p class="subtle">{{p.reverse?'退汇':'到账'}}</p></td>
              </tr></tbody>
            </table>
          </div>
        </template>
        <div class="row-between">
          <h3>异议记录 · {{r.claims.length}}</h3>
          <button v-if="r.amount>0" class="btn-link" @click="open">提出异议</button>
        </div>
        <div v-if="r.claims.length" class="surface grid-wrap">
          <table class="grid-table small">
            <thead><tr><th>登记</th><th>事由</th><th>承办</th><th class="num">金额</th><th>进度</th></tr></thead>
            <tbody><tr v-for="c in r.claims" :key="c.id">
              <td><button class="stub-number" @click="claim=c.id">{{c.id}}</button><p class="subtle">{{c.opened}}</p></td>
              <td>{{c.category}}<p class="subtle">{{c.statement}}</p></td><td>{{c.owner||'待分派'}}</td>
              <td class="num">{{money(c.amount,currency)}}</td><td><StateTag :value="c.state" :terms="progress"/></td>
            </tr></tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions v-if="r">
      <button class="btn" @click="emit('correct')">调整费用</button>
      <button class="btn" @click="holding=true">{{r.blocked?'解除暂缓':'暂缓付款'}}</button>
      <button v-if="r.amount>0" class="btn-primary" @click="emit('plan',id)">安排付款</button>
    </template>
  </Modal>
  <OfficeNote v-if="holding" :title="r?.blocked?'解除暂缓':'暂缓付款'" :subtitle="id" :pending="working"
    :error="reason" prompt="事由与经办凭据" @close="holding=false" @save="hold"/>
  <Modal v-if="dispute" title="提出异议" :subtitle="id" :pending="working" :error="reason"
    submit="登记异议" @close="dispute=false" @submit="apply">
    <div class="form-grid">
      <label class="field"><span>争议类别</span><input v-model.trim="draft.category" required></label>
      <label class="field"><span>涉及金额 · {{currency}}</span>
        <input v-model="draft.amount" type="number" :step="amountStep(currency)" :min="amountStep(currency)" required>
      </label>
      <label class="field"><span>承办人</span><input v-model.trim="draft.owner"></label>
      <label class="field"><span>答复期限</span><input v-model="draft.due" type="date" required></label>
      <label class="field span-all"><span>证明文号</span><input v-model.trim="draft.attachment"></label>
      <label class="field span-all"><span class="required">异议内容</span>
        <textarea v-model.trim="draft.statement" rows="3" required></textarea>
      </label>
    </div>
  </Modal>
  <ClaimSheet v-if="claim" :id="claim" @changed="update" @close="claim=''"/>
</template>
