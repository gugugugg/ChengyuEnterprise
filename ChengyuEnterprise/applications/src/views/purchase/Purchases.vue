<script setup lang="ts">
import { ref } from 'vue'
import { ChevronRight, Filter, Plus, RefreshCw, Scale } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { depot, depotId, today } from '@/core/station'
import { stamp, money, qty } from '@/core/format'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import DepotScope from '@/shared/DepotScope.vue'
import DocRef from '@/shared/DocRef.vue'
import Download from '@/shared/Download.vue'
import { byWarehouse, depotQuery } from '../stock/stock'
import { type OrderHeader, type Offer, type Outstanding, orderStates, orderColumns } from './purchase'
import NewOrder from './NewOrder.vue'
import PurchaseCard from './PurchaseCard.vue'
import CompareOffers from './CompareOffers.vue'

const {read,consume} = useJump()
const state = ref(read('status'))
const supplier = ref(read('supplier'))
const staff = ref('')
const code = ref(read('sku'))
const before = ref('')
const filters = ref(Boolean(supplier.value || code.value))
const late = ref(false)
const upcoming = ref(state.value==='open')
const selected = ref(read('id'))
const creating = ref(Boolean(read('new')))
const comparison = ref(false)
const offer = ref<Offer>()
const count = ref(0)
const showReceipt = ref(false)
const feed = useList<OrderHeader>('purchases',()=>({
  ...depotQuery(),status:state.value,supplier_id:supplier.value,operator:staff.value,
  sku:code.value,before:before.value,
}), {enabled:()=>!upcoming.value})
const lines = useList<Outstanding>('sourcing/outstanding',()=>({
  ...depotQuery(),supplier_id:supplier.value,overdue:late.value||undefined,
}), {enabled:upcoming})
function refresh() {
  if (upcoming.value) lines.refresh()
  else feed.refresh()
}
function select(id:string,receive=false) {
  selected.value = id
  showReceipt.value = receive
}
function browse(status:string) {
  state.value = status
  upcoming.value = status==='open'
}
function choose(item:Offer,q:number) {
  offer.value = item
  count.value = q
  comparison.value = false
  creating.value = true
}
function close() {
  creating.value = false
  offer.value = undefined
  selected.value = ''
  showReceipt.value = false
  if (read('new') || read('id')) consume('new','id','sku','amount','vendor')
}
function created(id:string) {
  close()
  select(id)
  refresh()
}
function clear() {
  staff.value = supplier.value = code.value = before.value = feed.search.value = ''
  late.value = false
  feed.find()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>{{ byWarehouse()?'采购订单':'采购中心' }}</h1><p>{{ depot.name }}　·　订货与交期跟进</p></div>
      <div class="actions">
        <DepotScope/>
        <RouterLink class="btn" :to="byWarehouse()?'/warehouse/planning':'/hq/planning'">补货计划</RouterLink>
        <RouterLink v-if="!byWarehouse()" class="btn" to="/hq/stock?view=fulfillment">采购履约</RouterLink>
        <button class="btn" @click="comparison=true"><Scale :size="16"/>供应商比价</button>
        <button class="btn-primary" @click="creating=true"><Plus :size="17"/>新建采购单</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!state" @click="browse('')">全部订单</button>
        <button :aria-pressed="upcoming" @click="browse('open')">待收明细</button>
        <button v-for="([label],key) in orderStates" :key="key" :aria-pressed="state===key" @click="browse(String(key))">{{ label }}</button>
      </div>
      <template v-if="upcoming">
        <div class="tools">
          <input v-model.trim="supplier" placeholder="供应商编码" aria-label="供应商编码">
          <label class="option"><input v-model="late" type="checkbox">仅已逾期</label>
          <button class="btn-link" @click="clear">清除</button>
          <button class="btn-icon push" title="刷新" @click="refresh"><RefreshCw :size="16"/></button>
        </div>
        <RecordSet :source="lines" v-slot="{items}" scroll label="暂无待收的采购明细">
          <table class="grid-table">
            <thead><tr><th>预计到货</th><th>采购单号</th><th>供应商</th><th>商品</th><th class="num">待收量</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.id+r.position">
                <td class="timestamp">
                  {{ r.expected }}
                  <span class="aux warning" v-if="r.expected<today">已逾期</span>
                </td>
                <td><DocRef link :code="r.id" @open="select(r.id)"/></td>
                <td class="memo">{{ r.supplier_name }}</td>
                <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }}</span></td>
                <td class="num weight">{{ qty(r.due_milli) }} {{ r.unit }}</td>
                <td class="fit"><button class="btn-link" @click="select(r.id,true)">收货<ChevronRight :size="14"/></button></td>
              </tr>
            </tbody>
          </table>
        </RecordSet>
      </template>
      <template v-else>
        <div class="tools">
          <SearchInput v-model="feed.search.value" placeholder="采购单号、供应商或外部单号" @submit="feed.find"/>
          <label class="field-inline">交期截至<input type="date" v-model="before"></label>
          <button class="btn" @click="filters=!filters"><Filter :size="15"/>更多筛选</button>
          <button class="btn-link" @click="clear">清除</button>
          <Download
            class="push" path="purchases" :query="feed.params.value"
            :columns="orderColumns" :file="'采购订单_'+depotId+'_'+today"
          />
          <button class="btn-icon" title="刷新" @click="refresh"><RefreshCw :size="16"/></button>
        </div>
        <div v-if="filters" class="tools extra">
          <input v-model.trim="supplier" placeholder="供应商编码" aria-label="供应商编码">
          <input v-model.trim="code" placeholder="包含货号" aria-label="包含货号">
          <input v-model.trim="staff" placeholder="采购员全名" aria-label="采购员全名">
        </div>
        <RecordSet :source="feed" v-slot="{items}" label="没有符合条件的采购单" scroll>
          <table class="grid-table">
            <thead>
              <tr>
                <th>采购单号 / 日期</th><th>供应商</th><th>交期</th><th>采购员</th>
                <th class="num">订单金额</th><th class="num">已收金额</th><th>状态</th><th class="stick">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in items" :key="r.id" class="clickable" @click="select(r.id)">
                <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
                <td><div class="main-item">{{ r.supplier_name }}</div><span class="aux">{{ r.supplier_id }}</span></td>
                <td class="timestamp">{{ r.expected }}</td>
                <td class="nowrap">{{ r.operator }}</td>
                <td class="num weight">{{ money(r.total,r.currency,true) }}<span class="aux">{{ r.currency }}</span></td>
                <td class="num">{{ money(r.received_cost,r.currency) }}</td>
                <td><StateTag :value="r.status" :terms="orderStates"/></td>
                <td class="stick fit">
                  <div class="row-buttons" @click.stop>
                    <button class="btn-link" @click="select(r.id)">详情</button>
                    <button v-if="['ordered','partial'].includes(r.status)" class="btn-link" @click="select(r.id,true)">收货</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </RecordSet>
      </template>
    </section>
    <CompareOffers v-if="comparison" @close="comparison=false" @order="choose"/>
    <NewOrder
      v-if="creating" :vendor="offer?.supplier_id || read('vendor')"
      :sku="offer?.sku || (read('new')?read('sku'):'')"
      :quantity="offer ? count : Number(read('amount'))"
      :expected="offer?.expected" @created="created" @close="close"
    />
    <PurchaseCard v-if="selected" :id="selected" :receive="showReceipt" @close="close" @changed="refresh"/>
  </main>
</template>

<style scoped>
.extra { padding-top: 0 }
</style>
