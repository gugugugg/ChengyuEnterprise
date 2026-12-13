<script setup lang="ts">
import { computed,ref } from 'vue'
import { Filter,Headset,RefreshCw,Search } from 'lucide-vue-next'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import { storeQuery } from '@/core/catalog'
import { shop,currency,storeName,workstation,today,shopId } from '@/core/station'
import { money,stamp } from '@/core/format'
import { payments } from '@/core/labels'
import { type Sale,type Refund,type Exchange,canReturn,channels,saleColumns,returnColumns } from '@/core/trade'
import DateRange from '@/shared/DateRange.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DocRef from '@/shared/DocRef.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import Download from '@/shared/Download.vue'
import TicketPanel from './TicketPanel.vue'
import RefundPanel from './RefundPanel.vue'
import Cases from './Cases.vue'
import ServicePanel from './ServicePanel.vue'
import ServiceForm from './ServiceForm.vue'

const {read,consume}=useJump()
const office=computed(()=>workstation.role==='hq')
const tab=ref(read('tab','tickets'))
const ticket=ref(read('id'))
const refund=ref(read('refund'))
const service=ref(read('case'))
const action=ref('')
const register=ref(false)
const focused=ref('')
const date=read('date')
const from=ref(date||read('from'))
const to=ref(date||read('to'))
const state=ref(read('status'))
const shift=ref(read('shift'))
const sku=ref(read('sku'))
const seller=ref(read('operator'))
const member=ref(read('member'))
const method=ref('')
const refundDate=ref('')
const all=ref(false)
const refined=ref(!!(sku.value||seller.value||shift.value||member.value))
const query=computed(()=>({
  store_id:all.value?undefined:shopId.value,shift_id:shift.value,member_id:member.value,
  operator:seller.value,sku:sku.value,status:state.value,from:from.value,to:to.value,
}))
const sales=useList<Sale>('orders',query,{enabled:()=>tab.value==='tickets'})
const returned=useList<Refund>('refunds',()=>({
  ...storeQuery(),method:method.value,date:refundDate.value,
}),{enabled:()=>tab.value==='refunds'})
const exchanged=useList<Exchange>('exchanges',()=>({...storeQuery(),order_id:focused.value}),{enabled:()=>tab.value==='exchanges'})
const services=ref<InstanceType<typeof Cases>>()
function show(id:string,command='') {
  service.value=refund.value=''
  action.value=command
  ticket.value=id
}
function close() {
  ticket.value=action.value=''
  if (read('id')) consume('id')
}
function showRefund(id:string) {
  close()
  service.value=''
  refund.value=id
}
function showService(id:string) {
  close()
  refund.value=''
  register.value=false
  tab.value='cases'
  service.value=id
  services.value?.refresh()
}
function refresh() {
  if (tab.value==='tickets') sales.refresh()
  if (tab.value==='refunds') returned.refresh()
  if (tab.value==='exchanges') exchanged.refresh()
  if (tab.value==='cases') services.value?.refresh()
}
function clear() {
  state.value=shift.value=member.value=sku.value=seller.value=from.value=to.value=sales.search.value=''
  all.value=false
  sales.find()
  consume('date','shift','member','sku','operator','from','to','status')
}
if (read('q')) {
  sales.search.value=read('q')
  sales.find()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>{{ office?'销售与售后':'交易与退货' }}</h1><p>{{ shop.name }}　·　{{ today }}</p></div>
      <div class="actions">
        <Download v-if="tab==='tickets'" path="orders" :columns="saleColumns" :query="sales.params.value" :file="'销售明细_'+today"/>
        <Download v-if="tab==='refunds'" path="refunds" :columns="returnColumns" :query="returned.params.value" :file="'退货明细_'+today"/>
        <button class="btn-primary" @click="register=true"><Headset :size="16"/>售后登记</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="tab==='tickets'" @click="tab='tickets'">销售小票</button>
        <button :aria-pressed="tab==='refunds'" @click="tab='refunds'">退款记录</button>
        <button :aria-pressed="tab==='exchanges'" @click="tab='exchanges'">换货单</button>
        <button :aria-pressed="tab==='cases'" @click="tab='cases'">售后工单</button>
        <span class="grow"/>
        <button class="refresh" @click="refresh" aria-label="刷新"><RefreshCw :size="16"/></button>
      </div>
      <template v-if="tab==='tickets'">
        <div class="tools">
          <SearchInput v-model="sales.search.value" placeholder="小票号、会员编号、收银员" @submit="sales.find"/>
          <select v-model="state" aria-label="退款状态">
            <option value="">全部状态</option><option value="paid">已收款</option>
            <option value="partial">部分退货</option><option value="refunded">已退清</option>
          </select>
          <button class="btn" @click="refined=!refined"><Filter :size="15"/>更多筛选</button>
          <label class="option"><input type="checkbox" v-model="all">含其他门店</label>
          <button class="btn-link push" @click="clear">清除</button>
        </div>
        <div class="tools extra">
          <DateRange v-model:from="from" v-model:to="to" presets clearable/>
        </div>
        <div class="tools extra" v-if="refined">
          <label class="field-inline">班次<input v-model.trim="shift" placeholder="班次编号"></label>
          <label class="field-inline">销售商品<input v-model.trim="sku" placeholder="商品货号"></label>
          <label class="field-inline">收银员<input v-model.trim="seller" placeholder="姓名"></label>
          <label class="field-inline">会员<input v-model.trim="member" placeholder="会员编号"></label>
        </div>
        <RecordSet :source="sales" scroll label="没有符合条件的小票" hint="可输入小票号或放宽日期范围" v-slot="{items}">
          <table class="grid-table">
            <thead><tr>
              <th>小票号 / 时间</th><th v-if="all">销售门店</th><th>收银员 / 会员</th>
              <th class="num">原金额</th><th class="num">折让</th><th class="num">实收</th><th class="num">已退</th>
              <th>状态</th><th class="stick">操作</th>
            </tr></thead>
            <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="show(r.id)">
              <td><DocRef :code="r.id" label="小票编号"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
              <td v-if="all">{{ storeName(r.store_id) }}</td>
              <td>{{ r.operator }}<span class="aux">{{ r.member_id||'非会员' }}</span></td>
              <td class="num">{{ money(r.gross,r.currency) }}</td><td class="num">{{ money(r.discount,r.currency) }}</td>
              <td class="num weight">{{ money(r.net,r.currency,true) }}<span class="aux" v-if="all">{{ r.currency }}</span></td>
              <td class="num">{{ r.refunded?money(r.refunded,r.currency):'—' }}</td>
              <td><StateTag :value="r.status"/></td>
              <td class="stick fit">
                <div class="row-buttons" @click.stop>
                  <button class="btn-link" @click="show(r.id)">详情</button>
                  <button v-if="canReturn(r)&&currency===r.currency" class="btn-link" @click="show(r.id,'return')">退换货</button>
                </div>
              </td>
            </tr></tbody>
          </table>
        </RecordSet>
      </template>
      <template v-else-if="tab==='refunds'">
        <div class="tools">
          <SearchInput v-model="returned.search.value" placeholder="退款单号、原单号、退款原因" @submit="returned.find"/>
          <select v-model="method" aria-label="退款方式">
            <option value="">全部渠道</option><option v-for="k in [...channels,'mixed']" :value="k" :key="k">{{ payments[k] }}</option>
          </select>
          <label class="field-inline">退款日<input type="date" v-model="refundDate"></label>
          <button class="btn-link" @click="refundDate=method=returned.search.value='';returned.find()">清除</button>
        </div>
        <RecordSet :source="returned" scroll v-slot="{items}" label="没有符合条件的退款记录">
          <table class="grid-table">
            <thead><tr><th>退款单 / 时间</th><th>原单 / 门店</th><th>原因</th><th>经办人</th><th>渠道</th><th class="num">退款金额</th><th class="stick">操作</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="showRefund(r.id)">
              <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
              <td><button class="btn-link mono" @click.stop="show(r.order_id)">{{ r.order_id }}</button><span class="aux">{{ storeName(r.sale_store) }}</span></td>
              <td><div class="main-item">{{ r.reason }}</div></td><td>{{ r.operator }}</td><td>{{ payments[r.method] }}</td>
              <td class="num weight">{{ money(r.amount,r.currency,true) }}</td>
              <td class="stick fit"><button class="btn-link">查看退款</button></td>
            </tr></tbody>
          </table>
        </RecordSet>
      </template>
      <template v-else-if="tab==='exchanges'">
        <form class="tools" @submit.prevent="focused=($event.target as HTMLFormElement).receipt.value.trim()">
          <input type="search" name="receipt" placeholder="原单号或换出小票号" @search="focused=($event.target as HTMLInputElement).value">
          <button class="btn"><Search :size="15"/>检索</button>
        </form>
        <RecordSet :source="exchanged" scroll label="暂无换货单" v-slot="{items}">
          <table class="grid-table">
            <thead><tr><th>换货单</th><th>原小票</th><th>退货单</th><th>换出小票</th><th>补差渠道</th><th class="num">差额 · {{ currency }}</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
              <td><button class="btn-link mono" @click="show(r.original_id)">{{ r.original_id }}</button></td>
              <td><button class="btn-link mono" @click="showRefund(r.refund_id)">{{ r.refund_id }}</button><span class="aux">退 {{ money(r.returned,currency) }}</span></td>
              <td><button class="btn-link mono" @click="show(r.replacement_id)">{{ r.replacement_id }}</button><span class="aux">收 {{ money(r.charged,currency) }}</span></td>
              <td>{{ payments[r.method] }}</td>
              <td class="num weight">{{ r.difference>0?'补收 ':r.difference<0?'退回 ':'' }}{{ money(Math.abs(r.difference),currency) }}</td>
            </tr></tbody>
          </table>
        </RecordSet>
      </template>
      <Cases v-else ref="services" @open="showService" @ticket="show"/>
    </section>
    <TicketPanel v-if="ticket" :id="ticket" :key="ticket" :action="action" @close="close" @changed="refresh"
      @sale="show" @service="showService" @refund="showRefund"/>
    <RefundPanel v-if="refund" :id="refund" @close="refund='';consume('refund')" @sale="show" @service="showService"/>
    <ServicePanel v-if="service" :id="service" @close="service='';consume('case')" @changed="refresh" @sale="show" @refund="showRefund"/>
    <ServiceForm v-if="register" @close="register=false" @saved="showService"/>
  </main>
</template>

<style scoped>
.extra { padding-top:0 }
.extra input { max-width:150px }
.tabs .refresh { padding:12px }
</style>
