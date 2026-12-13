<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { CalendarDays,Filter,RefreshCw,ShoppingBag,PackageCheck } from 'lucide-vue-next'
import {
  type WebOrder,type OrderInfo,type Backlog,orderColumns,nextStage,stateOf,serviceModes,phases,marketplaces,command,
} from '@/core/commerce'
import { shopId,stores,depotStore,depotId,today,storeName,workstation } from '@/core/station'
import { useList,useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { money,stamp } from '@/core/format'
import { notify } from '@/core/notices'
import { post } from '@/core/rpc'
import SearchInput from '@/shared/SearchInput.vue'
import DateRange from '@/shared/DateRange.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import Download from '@/shared/Download.vue'
import Ask from '@/shared/Ask.vue'
import AsyncState from '@/shared/AsyncState.vue'
import OnlineDraft from './OnlineDraft.vue'
import OnlineOrderPanel from './OnlineOrderPanel.vue'
import DeliverySchedule from './DeliverySchedule.vue'
import Pickups from './Pickups.vue'
import Returns from './Returns.vue'
import ReturnRequest from './ReturnRequest.vue'
import ReturnPanel from './ReturnPanel.vue'

const {read,consume}=useJump()
const counter=workstation.role==='pos'
const warehouse=workstation.role==='warehouse'
const outlets=computed(()=>warehouse?stores.value.filter(s=>s.warehouse_id===depotId.value):stores.value)
const initial=warehouse?depotStore.value.id:shopId.value
const site=ref(counter?shopId.value:read('store',initial))
const view=ref(read('tab','orders'))
const state=ref(read('status'))
const selected=ref(read('id'))
const delivery=ref(read('delivery'))
const channel=ref('')
const from=ref(read('from'))
const to=ref(read('to'))
const buyer=ref(read('member'))
const slot=ref(read('slot'))
const active=ref(false)
const district=ref('')
const more=ref(!!(slot.value||buyer.value))
const action=ref('')
const step=ref('')
const ticket=shallowRef<OrderInfo>()
const aftercare=ref(read('return'))
const tabs:Record<string,string>={orders:'订单清单',pickup:'到店自提',returns:'售后退回',calendar:'配送日历'}
const {data:regional,loading,error,refresh}=useRead<{connection:string}>('online/status')
const ready=computed(()=>regional.value?.connection==='online')
const {data:backlog,refresh:reload}=useRead<Backlog>('online/backlog',()=>({store_id:site.value}),()=>!!site.value&&ready.value)
const feed=useList<WebOrder>('web-orders',()=>({
  store_id:site.value,group:!site.value,warehouse_id:warehouse?depotId.value:undefined,
  status:state.value,delivery:delivery.value,channel:channel.value,active:active.value,
  member_id:buyer.value,district:district.value,slot_id:slot.value,from:from.value,to:to.value,
}),{enabled:ready})
if (read('q')) {
  feed.search.value=read('q')
  feed.find()
}
const counts=computed(()=>{
  const indexed:Record<string,number>={}
  for (const s of backlog.value?.states||[]) indexed[s.status]=s.entries
  return indexed
})
const buttons:Record<string,string>={created:'待付款',paid:'待拣货',picking:'待出库',shipped:'待交付',completed:'已交付'}
function reset() {
  state.value=delivery.value=channel.value=buyer.value=slot.value=district.value=from.value=to.value=feed.search.value=''
  active.value=false
  feed.find()
}
function filter(status:string) {
  const undo=state.value===status&&from.value===backlog.value?.date&&to.value===from.value
  reset()
  if (!undo&&backlog.value) {
    from.value=to.value=backlog.value.date
    state.value=status
  }
  view.value='orders'
}
function close() {
  step.value=selected.value=''
  if (read('id')) consume('id')
}
function open(id:string,next='') {
  step.value=next
  selected.value=id
}
const salt=ref(0)
function refreshAll() {
  feed.refresh()
  reload()
  salt.value++
}
function saved(o:OrderInfo) {
  action.value=''
  site.value=o.store_id
  view.value='orders'
  reset()
  refreshAll()
  open(o.id)
}
function claim(o:OrderInfo) {
  ticket.value=o
  action.value='return'
}
function submitted(doc:{id:string}) {
  action.value=''
  close()
  aftercare.value=doc.id
  view.value='returns'
  refreshAll()
}
function original(id:string) {
  aftercare.value=''
  open(id)
}
async function expire() {
  const data=await post<{cancelled:string[];exceptions:{id:string;reason:string}[]}>('online/expire',command(site.value))
  notify('已取消 '+data.cancelled.length+' 张逾期订单',data.exceptions.map(r=>r.id+' '+r.reason).join(' · '))
  refreshAll()
}
watch(site,reset)
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div>
        <h1>{{ counter?'自提与配送':'线上订单' }}</h1>
        <p>{{ storeName(site) }}　·　{{ backlog?.date||today }}</p>
      </div>
      <div class="actions" v-if="ready">
        <select v-if="!counter" v-model="site" aria-label="履约门店">
          <option value="">{{ warehouse?'本仓全部门店':'全部门店' }}</option>
          <option v-for="s in outlets" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
        <button class="btn-icon" aria-label="刷新" @click="refreshAll"><RefreshCw :size="17"/></button>
        <button class="btn-primary" v-if="site" @click="action='new'"><ShoppingBag :size="16"/>代客下单</button>
      </div>
    </header>
    <AsyncState :loading :error :empty="!ready" @retry="refresh">
      <template #empty>
        <h3>区域订货中心未连接</h3>
        <button class="btn" @click="refresh">重新连接</button>
      </template>
      <section class="surface queue" v-if="site&&backlog">
        <span class="today"><CalendarDays :size="17"/>{{ backlog.date }} 下单</span>
        <button v-for="(label,key) in buttons" :key :aria-pressed="state===key&&from===backlog.date&&to===from&&view==='orders'"
          @click="filter(key)">
          <span>{{ label }}</span><strong>{{ counts[key]||0 }}</strong>
        </button>
      </section>
      <div class="row-between wrap">
        <div class="tabs">
          <button v-for="(label,key) in tabs" :key :aria-pressed="view===key" @click="view=key">{{ label }}</button>
        </div>
        <button v-if="backlog?.expired.length" class="btn-link negative" @click="action='expire'">
          处理逾期未付款 · {{ backlog.expired.length }}
        </button>
      </div>
      <section class="surface" v-if="view==='orders'">
        <div class="tools">
          <SearchInput placeholder="订单号、运单号、姓名或电话" v-model="feed.search.value" @submit="feed.find"/>
          <select v-model="state" aria-label="订单状态">
            <option value="">全部状态</option>
            <option v-for="(term,key) in phases" :key :value="key">{{ term[0] }}</option>
          </select>
          <select v-model="delivery" aria-label="履约方式">
            <option value="">全部履约方式</option>
            <option v-for="(label,key) in serviceModes" :key :value="key">{{ label }}</option>
          </select>
          <button class="btn" @click="more=!more"><Filter :size="16"/>更多筛选</button>
          <button class="btn-link" @click="reset">清除</button>
          <span class="grow"/>
          <Download path="web-orders" :query="feed.params.value" :columns="orderColumns" :file="'线上订单_'+today"/>
        </div>
        <div class="tools extra">
          <DateRange v-model:from="from" v-model:to="to" presets clearable/>
          <label class="row-tight"><input type="checkbox" v-model="active">仅履约中</label>
        </div>
        <div v-if="more" class="tools extra">
          <select v-model="channel" aria-label="下单来源">
            <option value="">全部来源</option>
            <option v-for="(label,key) in marketplaces" :key :value="key">{{ label }}</option>
          </select>
          <input placeholder="会员编号" v-model.trim="buyer"><input placeholder="时段编号" v-model.trim="slot">
          <input placeholder="配送区" v-model.trim="district">
        </div>
        <RecordSet :source="feed" scroll>
          <template #empty>
            <PackageCheck :size="32"/><p>没有符合条件的订单</p>
            <button class="btn" v-if="site" @click="action='new'">新增订单</button>
          </template>
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr>
                <th>订单编号 / 创建时间</th><th>收货人</th><th>来源 / 门店</th><th>履约方式</th>
                <th class="num">应收金额</th><th>状态</th><th class="stick">操作</th>
              </tr></thead>
              <tbody><tr v-for="o in items" :key="o.id" class="clickable" @click="open(o.id)">
                <td><DocRef :code="o.id" label="订单号"/><span class="aux">{{ stamp(o.created_at) }}</span></td>
                <td><strong>{{ o.recipient }}</strong><span class="aux">{{ o.phone }}</span></td>
                <td>{{ marketplaces[o.channel]||o.channel }}<span class="aux">{{ storeName(o.store_id) }}</span></td>
                <td>{{ serviceModes[o.delivery] }}<span class="aux">{{ o.tracking||o.district||o.location_code }}</span></td>
                <td class="num weight">{{ money(o.net,o.currency,true) }}<span v-if="!site" class="aux">{{ o.currency }}</span></td>
                <td>
                  <StateTag :value="o.status" :terms="phases" :label="stateOf(o)"/>
                  <span class="aux" v-if="o.status==='created'">限 {{ stamp(o.deadline) }}</span>
                </td>
                <td class="stick fit"><div class="row-buttons">
                  <button class="btn-link">查看</button>
                  <button v-if="nextStage(o)" class="btn-link" @click.stop="open(o.id,nextStage(o)?.key)">{{ nextStage(o)?.name }}</button>
                </div></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </section>
      <DeliverySchedule v-if="view==='calendar'&&site" :store="site" :key="site+salt" @open="open"/>
      <p class="surface empty-state" v-if="view==='calendar'&&!site">请选择一个履约门店查看配送日历。</p>
      <Pickups v-if="view==='pickup'" :key="site+salt" :store="site" @open="open"/>
      <Returns v-if="view==='returns'" :key="site+salt" :store="site" @claim="aftercare=$event" @order="open"/>
    </AsyncState>
    <OnlineDraft v-if="action==='new'" :store="site" :pickup="counter||view==='pickup'" @close="action=''" @saved="saved"/>
    <OnlineOrderPanel v-if="selected" :id="selected" :start="step" @close="close" @changed="refreshAll" @refund="claim"/>
    <ReturnRequest v-if="action==='return'&&ticket" :order="ticket" @saved="submitted" @close="action=''"/>
    <ReturnPanel v-if="aftercare" :id="aftercare" @close="aftercare='';consume('return')" @order="original" @changed="refreshAll"/>
    <Ask v-if="action==='expire'" title="清理逾期未付款订单" submit="取消逾期订单" :operation="expire" danger @close="action=''">
      <p>按当前时间取消 {{ storeName(site) }} 已过付款期限的未付款订单，释放库存和预约时段。</p>
    </Ask>
  </main>
</template>

<style scoped>
.queue { display:grid; grid-template-columns:auto repeat(5,minmax(98px,1fr)); overflow:auto }
.queue>button,.queue>.today { padding:13px 16px; display:flex; gap:9px; align-items:center; justify-content:center; white-space:nowrap }
.today { color:var(--subtle); font-size:12px }
.queue>button { border-left:1px solid var(--line); transition:background .12s }
.queue>button:hover,.queue>button[aria-pressed=true] { background:var(--foam); color:var(--port) }
.queue>button strong { font-size:20px; font-weight:660; font-variant-numeric:tabular-nums; color:var(--port) }
.extra { padding-top:0 }
</style>
