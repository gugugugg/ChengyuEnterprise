<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Printer,RefreshCw } from 'lucide-vue-next'
import { useJump } from '@/core/params'
import { useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { chargeStates,dockScope,postDock,way,type Charge,type Statement,type Fee } from '@/core/receiving'
import { expenseState,type Expense } from '@/core/expenses'
import { depot,depotId,depotCurrency as unit,today } from '@/core/station'
import { printSheets } from '@/core/paper'
import { stamp,money,shiftDays } from '@/core/format'
import { byWarehouse } from '../stock/stock'
import DepotScope from '@/shared/DepotScope.vue'
import DateRange from '@/shared/DateRange.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import FeeSummary from './FeeSummary.vue'
import Throughput from './Throughput.vue'

const jump=useJump()
const tab=ref(jump.read('view','book'))
const carrier=ref(jump.read('carrier'))
const date=jump.read('day')
const start=ref(date||shiftDays(today.value,-29))
const end=ref(date||today.value)
const state=ref('')
const expense=ref(jump.read('expense'))
const selected=ref<string[]>([])
const applicant=ref('')
const dept=ref('配送中心')
const issued=ref('')
const invoice=ref<Charge>()
const refNo=ref('')
const {perform,working,reason}=useAction()
const range=computed(()=>({from:start.value,to:end.value,carrier:carrier.value}))
const rules=dockScope(()=>({...range.value,status:state.value,expense:expense.value}))
const {data,error,loading,refresh}=useRead<Statement>('inbound/statements',rules)
const detail=useRead<{items:{fee:Fee}[]}>('inbound/charges',
  dockScope(()=>({visit:invoice.value?.visit,from:invoice.value?.day,to:invoice.value?.day})),()=>!!invoice.value)
const items=computed(()=>data.value?.items||[])
const subset=computed(()=>items.value.filter(r=>selected.value.includes(r.id)))
const amount=computed(()=>subset.value.reduce((s,r)=>s+r.amount,0))
const candidate=computed(()=>subset.value[0]?.carrier)
const turns=ref<InstanceType<typeof Throughput>>()
function update(){
  refresh()
  turns.value?.refresh()
}
function choose(r:Charge) {
  invoice.value=r
  refNo.value=r.reference||r.waybill||''
}
function confirm(){
  perform(async()=>{
    await postDock('charges/'+invoice.value!.id+'/confirm',{reference:refNo.value})
    notify('承运联对账完成',invoice.value!.carrier)
    invoice.value=undefined
    refresh()
  },true)
}
function submit(){
  perform(async()=>{
    const r=await postDock<Expense>('statements/submit',{
      ...range.value,dept:dept.value,carrier:candidate.value,charges:selected.value,
    })
    issued.value=r.id
    notify('已提交费用报支',r.id+'　'+money(r.amount,r.currency,true))
    applicant.value=''
    selected.value=[]
    refresh()
  },true)
}
function print(){
  printSheets({
    title:depot.value.name+' 装卸费对账单',
    meta:[start.value+' 至 '+end.value+'　'+unit.value+'　'+(carrier.value||'全部承运方')],
    columns:['日期','承运联','承运方','车牌','运单','金额','对账号','费用单'],
    rows:items.value.map(c=>[c.day,c.id,c.carrier,c.plate,c.waybill,money(c.amount,c.currency),c.reference,c.expense]),
    after:['合计 '+money(items.value.reduce((n,c)=>n+c.amount,0),unit.value,true),'月台经办　　　　　　　　　　　承运方　　　　　　财务'],
  })
}
watch([rules,depotId],()=>{selected.value=[];issued.value=''})
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>{{byWarehouse()?'月台交费':'承运费用'}}</h1><p>{{depot.name}}　/　承运联、对账与报支</p></div>
      <div class="actions">
        <DepotScope/>
        <button class="btn" @click="update"><RefreshCw :size="16"/>刷新</button>
        <button v-if="tab==='book'" class="btn" :disabled="!items.length" @click="print"><Printer :size="16"/>打印对账单</button>
        <RouterLink class="btn-primary" :to="way()">到货月台</RouterLink>
      </div>
    </header>
    <div v-if="issued" class="surface">
      <div class="paper-control"><b>费用报支已送审</b>
        <span v-if="byWarehouse()">{{issued}}</span>
        <RouterLink v-else class="btn-link" :to="{path:'/hq/expenses',query:{id:issued}}">{{issued}}</RouterLink>
        <span class="grow"/><button class="btn-link" @click="issued=''">收起</button>
      </div>
    </div>
    <section class="surface">
      <nav class="tabs">
        <button :aria-pressed="tab==='book'" @click="tab='book'">承运方对账</button>
        <button :aria-pressed="tab==='time'" @click="tab='time'">月台周转</button>
      </nav>
      <div class="tools">
        <DateRange presets v-model:from="start" v-model:to="end"/>
        <input type="search" aria-label="承运方" placeholder="承运方全名" v-model.trim="carrier">
        <template v-if="tab==='book'">
          <select v-model="state" aria-label="对账状态"><option value="">全部承运联</option>
            <option v-for="([label],k) in chargeStates" :key="k" :value="k">{{label}}</option>
          </select>
          <input type="search" aria-label="费用单" placeholder="报支编号" v-model.trim="expense">
        </template>
      </div>
      <AsyncState v-if="tab==='book'" :error :loading :empty="!items.length" label="期间内没有应结装卸费" @retry="refresh">
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>承运方</th><th class="num">车次</th><th class="num">总额 · {{unit}}</th>
              <th class="num">待对账</th><th class="num">可报支</th><th class="num">已申请</th></tr></thead>
            <tbody><tr v-for="r in data?.rows" :key="r.carrier">
              <td><button class="btn-link" @click="carrier=r.carrier">{{r.carrier}}</button></td>
              <td class="num">{{r.visits}}</td><td class="num"><b>{{money(r.amount,unit)}}</b></td>
              <td class="num">{{money(r.unconfirmed||0,unit)}}</td><td class="num">{{money(r.due||0,unit)}}</td>
              <td class="num">{{money(r.filed||0,unit)}}</td>
            </tr></tbody>
          </table>
        </div>
      </AsyncState>
      <Throughput v-else ref="turns" :filter="range"/>
    </section>
    <section class="surface" v-if="tab==='book'&&items.length">
      <div class="paper-control">
        <b>承运联明细</b><span class="subtle">按离场日归集。勾选同一承运方已对账的费用。</span>
        <span class="grow"/>
        <b v-if="subset.length">{{subset.length}} 笔　{{money(amount,unit,true)}}</b>
        <button class="btn-primary" :disabled="!candidate" @click="applicant=candidate||''">汇总报支</button>
      </div>
      <div class="grid-wrap"><table class="grid-table">
        <thead><tr><th>选入</th><th>承运联</th><th>承运方 / 车牌</th><th>预约</th><th class="num">应付</th>
          <th>对账</th><th>报支</th><th/></tr></thead>
        <tbody><tr v-for="r in items" :key="r.id">
          <td><input type="checkbox" v-model="selected" :value="r.id" :aria-label="'选入'+r.id"
            :disabled="!!r.expense||r.status!=='confirmed'||!!candidate&&r.carrier!==candidate"></td>
          <td><button class="btn-link" @click="choose(r)">{{r.id}}</button><p class="subtle">{{r.day}}</p></td>
          <td>{{r.carrier}}<p class="subtle">{{r.plate||r.driver}}</p></td>
          <td><RouterLink class="btn-link" :to="{path:way(),query:{id:r.visit,day:r.day}}">{{r.visit}}</RouterLink>
            <p class="subtle">{{r.bay}} · {{r.sender}}</p></td>
          <td class="num">{{money(r.amount,r.currency)}}</td>
          <td><StateTag :value="r.status" :terms="chargeStates"/><p class="subtle">{{r.reference}}</p></td>
          <td><template v-if="r.expense">
            <StateTag :value="r.progress" :terms="expenseState"/>
            <p v-if="byWarehouse()" class="subtle">{{r.expense}}</p>
            <p v-else><RouterLink class="btn-link" :to="{path:'/hq/expenses',query:{id:r.expense}}">{{r.expense}}</RouterLink></p>
          </template><span v-else>—</span></td>
          <td><button class="btn-link" @click="choose(r)">{{r.status==='pending'?'核对':'查明细'}}</button></td>
        </tr></tbody>
      </table></div>
    </section>
    <Modal v-if="invoice" title="承运联" size="lg" :subtitle="invoice.id+' · '+invoice.carrier"
      :submit="invoice.status==='pending'?'确认对账':undefined" :pending="working" :error="reason"
      @submit="confirm" @close="invoice=undefined">
      <div class="stack">
        <div class="actions">
          <StateTag :value="invoice.status" :terms="chargeStates"/>
          <span>{{invoice.plate}}　{{invoice.driver}}　{{invoice.waybill}}</span>
          <span class="grow"/><span>入场 {{stamp(invoice.gate_in)}}　离场 {{stamp(invoice.gate_out)}}</span>
        </div>
        <AsyncState :error="detail.error.value" :loading="detail.loading.value" @retry="detail.refresh">
          <FeeSummary v-if="detail.data.value?.items[0]" :fee="detail.data.value.items[0].fee" :unit="invoice.currency"/>
        </AsyncState>
        <label class="field"><span>对账号</span><input v-model.trim="refNo" :readonly="invoice.status!=='pending'" placeholder="沿用运单号"></label>
      </div>
    </Modal>
    <Modal v-if="applicant" title="装卸费报支" :subtitle="candidate" :error="reason" :pending="working"
      submit="提交报支" @submit="submit" @close="applicant=''">
      <div class="stack">
        <label class="field"><span>承担部门</span><input v-model.trim="dept" required></label>
        <div class="paper-control" v-for="r in subset" :key="r.id">
          <span>{{r.day}}　{{r.plate}}</span><span>{{r.id}}</span><b>{{money(r.amount,r.currency)}}</b>
        </div>
        <div class="paper-control"><b>合计</b><b>{{money(amount,unit,true)}}</b></div>
      </div>
    </Modal>
  </main>
</template>
