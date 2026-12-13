<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus, RefreshCw } from 'lucide-vue-next'
import { chargeNames, type Obligation, type Tenant } from '@/core/mall'
import { progress, type Accounts, type Charge, type Claim, type Entry, type Fee } from '@/core/bursar'
import { current } from '@/core/district'
import { useJump } from '@/core/params'
import { useRead, useList } from '@/core/lists'
import { currency, shop, today, storeShort } from '@/core/station'
import { money, stamp } from '@/core/format'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import ClaimSheet from './ClaimSheet.vue'
import ChargeSheet from './ChargeSheet.vue'
import DebtSheet from './DebtSheet.vue'
import FundLedger from './FundLedger.vue'
import PaymentPlan from './PaymentPlan.vue'
import PaymentSheet from './PaymentSheet.vue'
import Remittances from './Remittances.vue'

const jump=useJump()
const tenant=ref(jump.read('tenant'))
const source=ref(jump.read('source'))
const order=ref(jump.read('order'))
const entry=ref(jump.read('id'))
const date=ref(jump.read('date',today.value))
const phase=ref('')
const version=ref(0)
const kind=ref('')
const tab=ref(entry.value?'entries':'orders')
const hold=ref(false)
const owner=ref('')
const overdue=ref(false)
const editing=ref<Charge>()
const target=ref('')
const creating=ref(false)
const draft=ref(false)
const chosen=ref('')
const claim=ref('')
const selector=current(()=>({tenant:tenant.value}))
const companies=useList<Tenant>('mall/tenants',current(),{size:120})
const orders=useList<Obligation>('mall/obligations',current(()=>({
  ...selector.value,kind:kind.value,source:source.value,blocked:hold.value?1:undefined,to:date.value,
})),{enabled:()=>tab.value==='orders'})
const charges=useList<Charge>('mall/charges',selector,{enabled:()=>tab.value==='charges'})
const claims=useList<Claim>('mall/claims',current(()=>({
  ...selector.value,owner:owner.value,overdue:overdue.value?1:undefined,
})),{enabled:()=>tab.value==='claims'})
const fees=useRead<Fee[]>('mall/fees',current())
const funds=useRead<Accounts>('mall/funds',current(()=>({as_of:date.value})))
const entries=useList<Entry>('mall/instructions',current(()=>({
  ...selector.value,state:phase.value,
})),{enabled:()=>tab.value==='entries'})
const merchants=computed(()=>Object.fromEntries(companies.items.value.map(x=>[x.id,x.alias])))
const types=computed(()=>Object.fromEntries((fees.data.value||[]).map(x=>[x.code,x.name])))
const pages:Record<string,string>={orders:'应付清册',charges:'费用调整',claims:'异议簿',funds:'资金专户',entries:'付款交接',log:'收付流水'}
function reload(){
  version.value++
  if(tab.value==='orders')orders.refresh()
  if(tab.value==='entries')entries.refresh()
  if(tab.value==='charges')charges.refresh()
  if(tab.value==='claims')claims.refresh()
  funds.refresh()
}
function plan(number=''){
  chosen.value=number
  draft.value=true
}
function request(value:string){
  draft.value=false
  order.value=phase.value=''
  entry.value=value
  tab.value='entries'
  reload()
}
function book(key:string){
  entry.value=claim.value=''
  order.value=key
}
function correct(charge?:Charge,number=''){
  editing.value=charge
  target.value=number
  creating.value=true
}
function received(){
  creating.value=false
  if(target.value)order.value=''
  tab.value='charges'
  reload()
}
function reset(){
  owner.value=tenant.value=source.value=kind.value=phase.value=''
  hold.value=overdue.value=false
  date.value=today.value
  jump.consume('source','tenant','date')
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>商户结款</h1><p>{{storeShort(shop)}}　/　{{currency}}　·　会计室与出纳交接</p></div>
      <div class="actions">
        <button class="btn" @click="reload"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="correct()"><Plus :size="16"/>费用申请</button>
        <button class="btn-primary" @click="plan()"><Plus :size="16"/>编制付款</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(label,k) in pages" :key="k" :aria-pressed="tab===k" @click="tab=k">{{label}}</button>
      </nav>
      <div class="tools">
        <label v-if="['orders','funds'].includes(tab)" class="row-tight">截至 <input v-model="date" type="date"></label>
        <template v-if="tab!=='funds'">
          <input v-model.trim="tenant" list="partners" aria-label="商户号" placeholder="商户号">
          <datalist id="partners"><option v-for="r in companies.items.value" :key="r.id" :value="r.id">{{r.name}}</option></datalist>
        </template>
        <template v-if="tab==='orders'">
          <input v-model.trim="source" placeholder="原始单据号" aria-label="原始单据号">
          <select v-model="kind" aria-label="款项类别"><option value="">全部款项</option>
            <option v-for="(label,k) in chargeNames" :key="k" :value="k">{{label}}</option>
          </select>
          <label class="row-tight"><input v-model="hold" type="checkbox">仅暂缓</label>
        </template>
        <template v-if="tab==='claims'">
          <input v-model.trim="owner" aria-label="承办人" placeholder="承办人">
          <label class="row-tight"><input v-model="overdue" type="checkbox">逾期未办</label>
        </template>
        <select v-if="tab==='entries'" v-model="phase" aria-label="付款进度">
          <option value="">全部进度</option>
          <option v-for="k in ['draft','authorized','sent','partial','closed','returned','cancelled']" :key="k" :value="k">
            {{progress[k][0]}}
          </option>
        </select>
        <button class="btn-link" @click="reset">重置</button>
      </div>
      <RecordSet v-if="tab==='orders'" :source="orders" label="未找到商户应付单" hint="请核对签账状态、营业日和商户号。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>应付单 / 挂账日</th><th>商户 / 柜号</th><th>款项</th><th>到期日</th><th>返还日</th>
              <th>原始单据</th><th class="num">原额</th><th>状态</th><th></th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="stub-number" @click="book(r.id)">{{r.id}}</button><p class="subtle">{{r.issued}}</p></td>
              <td><button class="btn-link" @click="jump.move('/hq/merchants',{id:r.tenant})">{{merchants[r.tenant]||r.tenant}}</button>
                <p class="subtle">{{r.counter}}</p>
              </td>
              <td>{{chargeNames[r.kind]||r.kind}}<p class="subtle">{{r.note}}</p></td>
              <td>{{r.due}}</td><td>{{r.releases||'—'}}</td>
              <td>
                <button v-if="r.origin==='folio'" class="stub-number" @click="jump.move('/hq/daily',{id:r.source})">{{r.source}}</button>
                <span v-else class="mono">{{r.source}}</span>
              </td>
              <td class="num">{{money(r.amount,r.currency)}}</td>
              <td><StateTag :value="r.blocked?'held':r.status" :terms="progress"/></td>
              <td><button class="btn-link" @click="book(r.id)">查办</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-if="tab==='charges'" :source="charges" label="尚无费用调整">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>申请 / 日期</th><th>商户</th><th>费用</th><th>调整事项</th><th class="num">补付 / 扣收</th>
              <th>经办</th><th>状态</th><th>应付单</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="stub-number" @click="correct(r)">{{r.id}}</button><p class="subtle">{{r.issued}}</p></td>
              <td>{{r.merchant}}<p class="subtle">{{r.tenant}}</p></td><td>{{types[r.kind]||r.kind}}</td>
              <td>{{r.description}}<p class="subtle">{{r.reference}}</p></td><td class="num">{{money(r.amount,currency)}}</td>
              <td>{{r.applicant}}<p class="subtle">{{r.reviewer}}</p></td>
              <td><StateTag :value="r.state" :terms="progress"/></td>
              <td>
                <button v-if="r.obligation" class="stub-number" @click="book(r.obligation)">{{r.obligation}}</button>
                <button v-else-if="r.state==='submitted'" class="btn-link" @click="correct(r)">复核</button>
              </td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-if="tab==='claims'" :source="claims" label="未找到商户异议">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>异议单 / 登记日</th><th>商户</th><th>争议内容</th><th class="num">涉及金额</th><th>承办</th>
              <th>答复期限</th><th>进度</th><th class="num">核减</th><th>原单</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="stub-number" @click="claim=r.id">{{r.id}}</button><p class="subtle">{{r.opened}}</p></td>
              <td>{{merchants[r.tenant]||r.tenant}}</td><td>{{r.category}}<p class="subtle">{{r.statement}}</p></td>
              <td class="num">{{money(r.amount,currency)}}</td><td>{{r.owner||'待分派'}}</td>
              <td :class="{warning:!r.closed&&r.due_at<today}">{{r.due_at}}</td>
              <td><StateTag :terms="progress" :value="r.state"/></td>
              <td class="num">{{money(r.deduction,currency)}}</td>
              <td><button class="stub-number" @click="book(r.obligation)">{{r.obligation}}</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <Remittances v-if="tab==='log'" :tenant="tenant" :accounts="funds.data.value" :version="version"
        @book="book" @changed="reload" @instruction="request"/>
      <FundLedger v-if="tab==='funds'" :accounts="funds.data.value" :loading="funds.loading.value"
        :error="funds.error.value" :as-of="date" @changed="funds.refresh"/>
      <RecordSet v-if="tab==='entries'" :source="entries" label="暂无商户付款">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>付款申请</th><th>结算日</th><th class="num">商户 / 笔数</th>
              <th class="num">划出金额</th><th class="num">预计费用</th><th>制单 / 复核</th><th>进度</th><th>更新</th><th></th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="btn-link" @click="entry=r.id">{{r.title}}</button><p class="subtle mono">{{r.id}}</p></td>
              <td>{{r.settlement}}</td><td class="num">{{r.parties}} / {{r.orders}}</td>
              <td class="num">{{money(r.total,currency)}}</td><td class="num">{{money(r.charges,currency)}}</td>
              <td>{{r.creator}} / {{r.reviewer||'—'}}</td><td><StateTag :value="r.state" :terms="progress"/></td>
              <td>{{stamp(r.changed)}}</td><td><button class="btn-link" @click="entry=r.id">查办</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <DebtSheet v-if="order" :id="order" :as-of="date" @close="order='';jump.consume('order')" @plan="plan"
      @changed="reload" @correct="correct(undefined,order)" @book="book" :key="order"/>
    <ChargeSheet v-if="creating" :tenant="tenant" :target="target" :entry="editing" :fees="fees.data.value||[]"
      @close="creating=false" @saved="received"/>
    <ClaimSheet v-if="claim" :id="claim" @close="claim=''" @changed="reload"/>
    <PaymentPlan v-if="draft" :order="chosen" :tenant="tenant" :as-of="date" :merchants="merchants"
      @close="draft=false" @created="request"/>
    <PaymentSheet v-if="entry" :id="entry" @close="entry='';jump.consume('id')" @book="book" @changed="reload"/>
  </section>
</template>
