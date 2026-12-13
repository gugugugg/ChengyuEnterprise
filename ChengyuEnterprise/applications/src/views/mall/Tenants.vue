<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus, RefreshCw } from 'lucide-vue-next'
import { accounts, type Tenant, type Balance, type Age, type Schedule } from '@/core/mall'
import { current } from '@/core/district'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { currency, today, storeShort, shop } from '@/core/station'
import { money, signedMoney, units } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import EnterpriseCard from './EnterpriseCard.vue'
import MerchantForm from './MerchantForm.vue'

const jump=useJump()
const id=ref(jump.read('id'))
const date=ref(today.value)
const tenant=ref('')
const tab=ref('directory')
const through=ref('')
const monthly=ref(false)
const include=ref(false)
const creation=ref(false)
const scope=ref('')
const local=ref(false)
const held=ref(false)
const listing=useList<Tenant>('mall/tenants',current(()=>({
  local:local.value?1:undefined,hold:held.value?1:undefined,base_currency:scope.value,
})))
const selection=current(()=>({tenant:tenant.value,as_of:date.value}))
const book=useRead<{rows:Balance[];totals:Balance}>('mall/controls',selection,()=>tab.value==='book')
const aging=useRead<{items:Age[];bands:number[]}>('mall/aging',current(()=>({
  ...selection.value,frozen:include.value?1:undefined,
})),()=>tab.value==='aging')
const releases=useRead<Schedule>('mall/release-calendar',current(()=>({
  ...selection.value,through:through.value,include_stopped:include.value?1:undefined,
  group:monthly.value?'month':'day',
})),()=>tab.value==='releases')
const sums=computed(()=>book.data.value?.totals)
const ages=computed(()=>{
  const bands=aging.data.value?.bands||[]
  return [{label:'未到期',sum:0},...bands.map((d,i)=>({
    label:(i?bands[i-1]+1:0)+'–'+d+' 天',sum:0,
  })),{label:'更早',sum:0}].map((line,i)=>{
    for(const r of aging.data.value?.items||[]){
      if(i===0)line.sum+=r.pending
      else if((i===1||r.age>bands[i-2])&&(i>bands.length||r.age<=bands[i-1]))line.sum+=r.amount
    }
    return line
  })
})
const tabs:Record<string,string>={directory:'商户目录',book:'总账勾稽',aging:'应付账龄',releases:'质保返还'}
function refresh(){
  if(tab.value==='directory')listing.refresh()
  if(tab.value==='book')book.refresh()
  if(tab.value==='aging')aging.refresh()
  if(tab.value==='releases')releases.refresh()
}
function ledger(code:string) {
  id.value=''
  tenant.value=code
  tab.value='book'
}
function opened(code:string){
  creation.value=false
  id.value=code
  listing.refresh()
}
function inquire(order:string) {
  jump.move('/hq/counter-pay',{order,date:date.value})
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>联营商户</h1><p>{{storeShort(shop)}}　/　{{currency}}　·　商户档案与往来账</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn-primary" @click="creation=true"><Plus :size="16"/>商户开户</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(label,k) in tabs" :key="k" @click="tab=k" :aria-pressed="tab===k">{{label}}</button>
      </nav>
      <template v-if="tab==='directory'">
        <div class="tools">
          <SearchInput v-model="listing.search.value" placeholder="企业、商户号、登记号或联系人" @submit="listing.find"/>
          <select aria-label="记账币种" v-model="scope"><option value="">全部币种</option>
            <option v-for="(label,k) in units" :key="k" :value="k">{{label}}</option>
          </select>
          <label class="row-tight"><input v-model="local" type="checkbox">仅本店经营</label>
          <label class="row-tight"><input v-model="held" type="checkbox">仅暂缓结款</label>
        </div>
        <RecordSet :source="listing" label="暂无符合条件的商户">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>商户</th><th>营业登记号</th><th>经营类别</th><th>联系人</th><th class="num">门店 / 营业柜</th>
                <th>结算</th><th>商户组</th><th></th></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><button class="btn-link" @click="id=r.id">{{r.name}}</button><p class="subtle">{{r.id}}　{{r.alias}}</p></td>
                <td>{{r.registration||'—'}}</td><td>{{r.category||'—'}}</td>
                <td>{{r.contact}}<p class="subtle">{{r.phone}}</p></td>
                <td class="num">{{r.shops}} / {{r.counters}}</td>
                <td>{{r.base_currency}} · {{accounts[r.collector]||r.collector}}
                  <StateTag v-if="r.hold" value="held" :terms="{held:['暂缓','orange']}"/>
                </td>
                <td>{{r.group_code}}</td>
                <td><button class="btn-link" @click="ledger(r.id)">往来账</button></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <template v-else>
        <div class="tools">
          <label class="row-tight">截至 <input v-model="date" type="date"></label>
          <input v-model.trim="tenant" list="companies" aria-label="商户号" placeholder="商户号">
          <datalist id="companies"><option v-for="r in listing.items.value" :key="r.id" :value="r.id">{{r.name}}</option></datalist>
          <template v-if="tab==='releases'">
            <label class="row-tight">返还至 <input v-model="through" type="date"></label>
            <label class="row-tight"><input v-model="monthly" type="checkbox">按月</label>
          </template>
          <label v-if="tab!=='book'" class="row-tight"><input v-model="include" type="checkbox">含暂缓款</label>
          <button class="btn-link" @click="tenant=through='';date=today">重置</button>
        </div>
        <AsyncState v-if="tab==='book'" :error="book.error.value" :loading="book.loading.value"
          :empty="!book.data.value?.rows.length" label="暂无往来款项" @retry="book.refresh">
          <dl v-if="sums" class="paper-band">
            <div><dt>商户余额</dt><dd>{{money(sums.balance,currency,true)}}</dd></div>
            <div><dt>总账余额</dt><dd>{{money(sums.book,currency,true)}}</dd></div>
            <div><dt>其中质保金</dt><dd>{{money(sums.book_deposit,currency,true)}}</dd></div>
            <div><dt>账面差额</dt><dd>{{signedMoney(sums.variance,currency)}}</dd></div>
          </dl>
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr><th>商户</th><th class="num">应付</th><th class="num">应扣</th><th class="num">已付</th>
              <th class="num">已抵</th><th class="num">暂缓</th><th class="num">留存</th><th class="num">可付</th>
              <th class="num">往来余额</th><th class="num">账差</th><th></th></tr></thead>
            <tbody><tr v-for="r in book.data.value?.rows" :key="r.tenant">
              <td><button class="btn-link" @click="id=r.tenant">{{r.name}}</button><p class="subtle">{{r.tenant}}</p></td>
              <td class="num">{{money(r.obligations,currency)}}</td><td class="num">{{money(r.deductions,currency)}}</td>
              <td class="num">{{money(r.paid,currency)}}</td><td class="num">{{money(r.offset,currency)}}</td>
              <td class="num">{{money(r.frozen,currency)}}</td><td class="num">{{money(r.retention,currency)}}</td>
              <td class="num">{{money(r.payable,currency)}}</td><td class="num">{{money(r.balance,currency)}}</td>
              <td class="num">{{signedMoney(r.variance,currency)}}</td>
              <td><button class="btn-link" @click="jump.move('/hq/counter-pay',{tenant:r.tenant,date})">查款</button></td>
            </tr></tbody>
          </table></div>
        </AsyncState>
        <AsyncState v-if="tab==='aging'" :error="aging.error.value" :loading="aging.loading.value"
          :empty="!aging.data.value?.items.length" label="暂无挂账" @retry="aging.refresh">
          <dl class="age-tray">
            <div v-for="r in ages" :key="r.label"><dt>{{r.label}}</dt><dd>{{money(r.sum,currency)}}</dd></div>
          </dl>
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr><th>原单</th><th>商户</th><th>到期日</th><th class="num">逾期天数</th><th class="num">未到期</th>
              <th class="num">已到期</th><th class="num">余额</th></tr></thead>
            <tbody><tr v-for="r in aging.data.value?.items" :key="r.ref">
              <td><button class="stub-number" @click="inquire(r.ref)">{{r.ref}}</button></td>
              <td><button class="btn-link" @click="id=r.seller">{{r.seller}}</button></td>
              <td>{{r.maturity}}</td><td class="num">{{r.age}}</td>
              <td class="num">{{money(r.pending,currency)}}</td><td class="num">{{money(r.amount,currency)}}</td>
              <td class="num">{{money(r.balance,currency)}}</td>
            </tr></tbody>
          </table></div>
        </AsyncState>
        <AsyncState v-if="tab==='releases'" :error="releases.error.value" :loading="releases.loading.value"
          :empty="!releases.data.value?.lines.length" label="暂无质保金待返还" @retry="releases.refresh">
          <dl class="age-tray">
            <div v-for="r in releases.data.value?.schedule" :key="r.period">
              <dt>{{r.period}} · {{r.orders}} 单</dt><dd>{{money(r.balance,currency)}}</dd>
              <small class="subtle">可返 {{money(r.ready,currency)}}</small>
            </div>
          </dl>
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr><th>原单</th><th>商户</th><th>专柜</th><th>签账日</th><th>可返还日</th>
              <th class="num">原留存</th><th class="num">可返</th><th class="num">暂扣</th><th class="num">待返余额</th></tr></thead>
            <tbody><tr v-for="r in releases.data.value?.lines" :key="r.ref">
              <td><button class="stub-number" @click="inquire(r.ref)">{{r.ref}}</button></td>
              <td><button class="btn-link" @click="id=r.seller">{{r.seller}}</button></td>
              <td>{{r.counter}}<p class="subtle">{{r.contract}}</p></td>
              <td>{{r.issued}}</td><td>{{r.due}}</td>
              <td class="num">{{money(r.held,currency)}}</td><td class="num">{{money(r.ready,currency)}}</td>
              <td class="num">{{money(r.restricted,currency)}}</td><td class="num">{{money(r.remaining,currency)}}</td>
            </tr></tbody>
          </table></div>
        </AsyncState>
      </template>
    </div>
    <MerchantForm v-if="creation" @close="creation=false" @saved="opened"/>
    <EnterpriseCard v-if="id" :id="id" :as-of="date" @close="id='';jump.consume('id')" @changed="refresh" @book="ledger"/>
  </section>
</template>

<style scoped>
.age-tray{display:flex;gap:8px 26px;flex-wrap:wrap;margin:0;padding:16px var(--space);border-bottom:1px solid var(--rule)}
.age-tray dt{font-size:13px;color:var(--quiet)}
.age-tray dd{margin:6px 0 0;font-variant-numeric:tabular-nums;font-size:18px;font-weight:var(--medium)}
</style>
