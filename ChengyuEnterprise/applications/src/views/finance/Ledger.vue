<script setup lang="ts">
import { computed,ref } from 'vue'
import { BookOpen,Filter,Library,RefreshCw,Scale } from 'lucide-vue-next'
import { useJump } from '@/core/params'
import { useRead,useList } from '@/core/lists'
import { type Account,type Entry,accountName,kinds,kindName,ledgerColumns } from '@/core/finance'
import { money,stamp } from '@/core/format'
import { storeQuery } from '@/core/catalog'
import { today,shop,currency,storeName } from '@/core/station'
import DateRange from '@/shared/DateRange.vue'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Download from '@/shared/Download.vue'
import DocRef from '@/shared/DocRef.vue'
import VoucherPanel from './VoucherPanel.vue'
import ChartBook from './ChartBook.vue'
import StatementPanel from './StatementPanel.vue'
import TrialPanel from './TrialPanel.vue'

const {read,consume}=useJump()
const from=ref(read('from',read('date')))
const to=ref(read('to',read('date')))
const code=ref(read('account'))
const entity=ref(read('counterpart'))
const role=ref(read('dimension'))
const kind=ref(read('kind'))
const operator=ref('')
const all=ref(false)
const advanced=ref(!!(entity.value||role.value))
const action=ref(read('trial')?'trial':'')
const selected=ref('')
const {data:chart,refresh:loadChart}=useRead<Account[]>('finance/accounts')
const filters=computed(()=>({
  ...(all.value?{}:storeQuery()),from:from.value,to:to.value,account:code.value,operator:operator.value,
  counterpart:entity.value,dimension:role.value,kind:kind.value,
}))
const feed=useList<Entry>('ledger',filters)
if (read('q')) {
  feed.search.value=read('q')
  feed.find()
}
function reset() {
  feed.search.value=code.value=kind.value=entity.value=role.value=from.value=to.value=operator.value=''
  all.value=false
  feed.find()
  consume('q','date','from','to','account','counterpart','dimension','kind')
}
function focusAccount(id:string) {
  code.value=id
  action.value=''
}
const selectedStore=ref<string>()
function openStatement(key:string,start?:string,end?:string,site?:string) {
  if (start) from.value=start
  if (end) to.value=end
  selectedStore.value=site
  code.value=key
  action.value='statement'
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>总账分录</h1><p>{{ shop.name }}　·　{{ currency }}　·　已记账业务</p></div>
      <div class="actions">
        <button class="btn" @click="action='chart'"><Library :size="16"/>科目表</button>
        <button class="btn" @click="openStatement(code)"><BookOpen :size="16"/>科目明细账</button>
        <button class="btn-primary" @click="action='trial'"><Scale :size="16"/>试算平衡</button>
      </div>
    </header>
    <section class="surface">
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="凭证号、科目、原单号或摘要" @submit="feed.find"/>
        <select v-model="code" aria-label="科目">
          <option value="">全部科目</option>
          <option v-for="r in chart" :key="r.code" :value="r.code">{{ accountName(r) }}</option>
        </select>
        <select v-model="kind" aria-label="业务类型">
          <option value="">全部业务</option><option v-for="(v,k) in kinds" :key="k" :value="k">{{ v }}</option>
        </select>
        <button class="btn" @click="advanced=!advanced"><Filter :size="16"/>更多筛选</button>
        <button class="btn-link" @click="reset">清除</button>
        <button class="btn-icon" aria-label="刷新" @click="feed.refresh"><RefreshCw :size="16"/></button>
      </div>
      <div class="tools extra">
        <DateRange v-model:from="from" v-model:to="to" presets clearable/>
        <span class="grow"/>
        <Download path="ledger" :query="feed.params.value" :columns="ledgerColumns" :file="'分录_'+today"/>
      </div>
      <div v-if="advanced" class="tools extra">
        <label class="field-inline">核算维度<input v-model.trim="role" placeholder="部门或项目"></label>
        <label class="field-inline">往来对象<input v-model.trim="entity" placeholder="完整名称或编号"></label>
        <label class="field-inline">经办人<input v-model.trim="operator" placeholder="姓名"></label>
        <label class="option"><input type="checkbox" v-model="all">含其他门店</label>
      </div>
      <RecordSet :source="feed" scroll v-slot="{items}" label="暂无符合条件的分录" hint="人工凭证记账后将进入总账">
        <table class="grid-table">
          <thead><tr>
            <th>凭证号 / 营业日</th><th v-if="all">门店</th><th>科目</th><th>摘要 / 原单</th>
            <th class="num">借方</th><th class="num">贷方</th><th>核算维度</th><th>经办人</th>
          </tr></thead>
          <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.voucher_id">
            <td>
              <DocRef :code="r.voucher_id" label="凭证号" link @open="selected=r.voucher_id"/>
              <span class="aux">{{ r.business_date }}　{{ kindName(r.kind) }}</span>
            </td>
            <td v-if="all">{{ storeName(r.store_id) }}<span class="aux">{{ r.currency }}</span></td>
            <td><button class="btn-link nowrap" @click.stop="openStatement(r.account,undefined,undefined,r.store_id)">{{ r.account_name }}</button>
              <span class="aux">{{ r.account }}</span></td>
            <td><div class="main-item">{{ r.memo }}</div><span class="aux mono">{{ r.ref }}</span></td>
            <td class="num weight">{{ r.debit?money(r.debit,r.currency):'—' }}</td>
            <td class="num weight">{{ r.credit?money(r.credit,r.currency):'—' }}</td>
            <td>{{ r.dimension||'—' }}<span class="aux">{{ r.counterpart }}</span></td>
            <td>{{ r.operator }}<span class="aux">{{ stamp(r.created_at) }}</span></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <ChartBook v-if="action==='chart'" @close="action=''" @changed="loadChart" @focus="focusAccount"/>
    <StatementPanel v-if="action==='statement'" :store="selectedStore" :account="code" :from="from" :to="to" :counterpart="entity" @close="action=''" @voucher="selected=$event"/>
    <TrialPanel v-if="action==='trial'" :from="from" :to="to" @close="action='';consume('trial')" @open="openStatement"/>
    <VoucherPanel v-if="selected" :id="selected" :key="selected" @open="selected=$event" @close="selected=''" @changed="feed.refresh"/>
  </main>
</template>

<style scoped>
.extra { padding-top:0 }
.tools select { max-width:180px }
.field-inline input { width:135px }
</style>
