<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { ChartNoAxesCombined,Plus,Printer } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { useJump } from '@/core/params'
import { useList,useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { storeForm,storeQuery } from '@/core/catalog'
import { currency,shop,today } from '@/core/station'
import { money,ratio,stamp } from '@/core/format'
import {
  type Expense,type ExpenseDetail,type ExpenseSummary,type Cost,expenseState,expenseColumns,printExpense,
} from '@/core/expenses'
import DocRef from '@/shared/DocRef.vue'
import DateRange from '@/shared/DateRange.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Download from '@/shared/Download.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import ExpenseForm from './ExpenseForm.vue'

const {read,consume}=useJump()
const selected=ref(read('id'))
const state=ref(read('status'))
const dept=ref('')
const employee=ref('')
const start=ref(today.value.slice(0,7)+'-01')
const end=ref(today.value)
const feed=useList<Expense>('finance/expenses',()=>({
  ...storeQuery(),status:state.value,dept:dept.value,applicant:employee.value,
}))
const {data:types}=useRead<Cost[]>('finance/expense-types')
const {data:r,loading,error,refresh}=useRead<ExpenseDetail>(()=>doc('finance/expenses',selected.value),storeQuery,()=>!!selected.value)
const action=ref('')
const source=shallowRef<ExpenseDetail>()
const method=ref('bank')
const memo=ref('')
const {perform,working,reason}=useAction()
const headings:Record<string,string>={approve:'确认报支',reject:'退回申请',pay:'登记付款'}
const {data:stats,error:failure,loading:calculating,refresh:readStats}=useRead<ExpenseSummary>('finance/expense-chart',()=>({
  ...storeQuery(),from:start.value,to:end.value,dept:dept.value,
}),()=>action.value==='summary')
function open(key:string,from?:ExpenseDetail) {
  action.value=key
  source.value=from
  memo.value=reason.value=''
  method.value='bank'
}
function close() {
  selected.value=''
  if (read('id')) consume('id')
}
function update(doc:ExpenseDetail) {
  if (doc.id===selected.value) r.value=doc
  else selected.value=doc.id
  action.value=''
  feed.refresh()
}
function act() {
  perform(async()=>{
    const key=action.value
    const result=await post<ExpenseDetail>(doc('finance/expenses',selected.value,key),{
      ...storeForm(),reason:memo.value.trim(),method:method.value,
    })
    notify(headings[key]+'成功',result.id)
    update(result)
  },true)
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>费用报支</h1><p>{{ shop.name }}　·　{{ currency }}</p></div>
      <div class="actions">
        <Download path="finance/expenses" :query="feed.params.value" :columns="expenseColumns" :file="'费用报支_'+today"/>
        <button class="btn" @click="open('summary')"><ChartNoAxesCombined :size="16"/>部门费用</button>
        <button class="btn-primary" @click="open('form')"><Plus :size="16"/>新建报支单</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!state" @click="state=''">全部申请</button>
        <button v-for="([v],k) in expenseState" :key="k" :aria-pressed="state===k" @click="state=k">{{ v }}</button>
      </div>
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="报支编号、用途或收款人" @submit="feed.find"/>
        <label class="field-inline">部门<input v-model.trim="dept" placeholder="部门名称"></label>
        <label class="field-inline">申请人<input v-model.trim="employee" placeholder="姓名"></label>
        <button class="btn-link" @click="dept=employee=state=feed.search.value='';feed.find()">清除</button>
      </div>
      <RecordSet :source="feed" scroll label="暂无费用报支记录" v-slot="{items}">
        <table class="grid-table">
          <thead><tr><th>报支编号 / 日期</th><th>费用用途</th><th>申请人 / 部门</th><th>收款人</th>
            <th class="num">报支金额</th><th>状态</th><th class="stick">操作</th>
          </tr></thead>
          <tbody><tr v-for="item in items" :key="item.id" class="clickable" @click="selected=item.id">
            <td><DocRef :code="item.id"/><span class="aux">{{ item.incurred }}</span></td>
            <td><div class="main-item">{{ item.purpose }}</div><span class="aux">提交于 {{ stamp(item.submitted_at) }}</span></td>
            <td>{{ item.applicant }}<span class="aux">{{ item.dept }}</span></td><td>{{ item.payee }}</td>
            <td class="num weight">{{ money(item.amount,item.currency,true) }}</td>
            <td><StateTag :terms="expenseState" :value="item.status"/></td>
            <td class="stick fit"><button class="btn-link">{{ item.status==='pending'?'审核':'详情' }}</button></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <Modal v-if="selected" size="lg" title="报支单" :subtitle="selected" drawer @close="close">
      <AsyncState :loading="loading" :error="error" @retry="refresh">
        <article v-if="r" class="stack-wide">
          <header class="row-between wrap">
            <div><div class="row-tight"><StateTag :value="r.status" :terms="expenseState"/><h2>{{ r.purpose }}</h2></div></div>
            <strong class="price">{{ money(r.amount,r.currency,true) }}</strong>
          </header>
          <p class="notch warn" v-if="r.rejection">退回原因　{{ r.rejection }}</p>
          <dl class="detail-grid three">
            <div><dt>申请人</dt><dd>{{ r.applicant }}</dd></div>
            <div><dt>部门</dt><dd>{{ r.dept }}</dd></div>
            <div><dt>收款人</dt><dd>{{ r.payee }}</dd></div>
            <div><dt>费用发生日</dt><dd>{{ r.incurred }}</dd></div>
            <div><dt>提交时间</dt><dd>{{ stamp(r.submitted_at) }}</dd></div>
            <div v-if="r.confirmed_at"><dt>审批人</dt><dd>{{ r.buyer }}<span class="aux">{{ stamp(r.confirmed_at) }}</span></dd></div>
            <div v-if="r.paid_at"><dt>支付时间</dt><dd>{{ stamp(r.paid_at) }}</dd></div>
            <div v-if="r.voucher_id"><dt>费用凭证</dt><dd>
              <RouterLink class="btn-link mono" :to="{path:'/hq/vouchers',query:{id:r.voucher_id}}">{{ r.voucher_id }}</RouterLink>
            </dd></div>
          </dl>
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr><th>费用项目</th><th>单据编号</th><th>明细</th><th class="num">金额</th></tr></thead>
              <tbody><tr v-for="l in r.lines" :key="l.position">
                <td>{{ types?.find(t=>t.code===l.type)?.name||l.type }}</td><td>{{ l.ref||'—' }}</td>
                <td>{{ l.detail }}</td><td class="num">{{ money(l.amount,r.currency) }}</td>
              </tr></tbody>
            </table>
          </div>
          <RouterLink v-if="r.voucher_id" :to="{path:'/hq/ledger',query:{q:r.id}}" class="btn-link">查看关联总账分录</RouterLink>
        </article>
      </AsyncState>
      <template #actions>
        <template v-if="r">
          <button class="btn" @click="printExpense(r,types||[])"><Printer :size="15"/>打印</button>
          <span class="grow"/>
          <template v-if="r.status==='pending'">
            <button class="btn-link danger" @click="open('reject')">退回</button>
            <button class="btn-primary" @click="open('approve')">确认报支</button>
          </template>
          <button v-if="r.status==='approved'" class="btn-primary" @click="open('pay')">登记付款</button>
          <button v-if="r.status==='returned'" class="btn-primary" @click="open('form',r)">修改后提交</button>
        </template>
      </template>
    </Modal>
    <Modal v-if="headings[action]&&r" size="sm" :title="headings[action]" :subtitle="r.id" submit="确认"
      :danger="action==='reject'" :pending="working" :error="reason" @submit="act" @close="open('')">
      <div class="stack">
        <div class="row-between"><span>收款人　{{ r.payee }}</span><strong>{{ money(r.amount,r.currency,true) }}</strong></div>
        <p>{{ r.dept }} · {{ r.purpose }}</p>
        <p class="gloss" v-if="action==='approve'">按单据明细记入各项费用和员工报销待付款。</p>
        <label class="field" v-if="action==='reject'">退回原因<textarea v-model.trim="memo" rows="3" required autofocus/></label>
        <div class="option-group" v-if="action==='pay'">
          <label class="option"><input type="radio" v-model="method" value="bank">银行转账</label>
          <label class="option"><input type="radio" v-model="method" value="cash">现金</label>
        </div>
      </div>
    </Modal>
    <ExpenseForm v-if="action==='form'" :source="source" :types="types||[]" @saved="update" @close="open('')"/>
    <Modal v-if="action==='summary'" title="部门费用" :subtitle="shop.name+' · '+(dept||'全部部门')+' · '+currency" size="lg" @close="open('')">
      <div class="stack-wide">
        <DateRange v-model:from="start" v-model:to="end" presets/>
        <AsyncState :loading="calculating" :error="failure" :empty="!stats?.lines.length" label="本期尚无已确认费用" @retry="readStats">
          <div class="row-between"><h3>已确认费用</h3><strong class="price">{{ money(stats?.total,currency,true) }}</strong></div>
          <div class="grid-wrap line" v-if="stats">
            <table class="grid-table">
              <thead><tr><th>部门</th><th>项目</th><th class="num">单数</th><th class="num">金额</th><th class="num">占比</th></tr></thead>
              <tbody><tr v-for="(l,i) in stats.lines" :key="i">
                <td>{{ l.dept }}</td><td>{{ l.name }}</td><td class="num">{{ l.documents }}</td>
                <td class="num">{{ money(l.amount,currency) }}</td><td class="num">{{ ratio(l.amount,stats.total) }}%</td>
              </tr></tbody>
            </table>
          </div>
        </AsyncState>
      </div>
    </Modal>
  </main>
</template>
