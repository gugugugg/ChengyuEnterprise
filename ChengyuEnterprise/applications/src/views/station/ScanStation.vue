<script setup lang="ts">
import { nextTick,ref,shallowRef } from 'vue'
import { ScanBarcode } from 'lucide-vue-next'
import { scanBarcode,type Scan } from '@/core/equipment'
import { currency,shift,refreshStatus } from '@/core/station'
import { money,qty,stamp,timeOf } from '@/core/format'
import { get,post,doc } from '@/core/rpc'
import { storeForm,storeQuery } from '@/core/catalog'
import { useAction,notify } from '@/core/notices'
import { useList } from '@/core/lists'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'

interface BatchLine {
  id:string
  sequence:number
  raw:string
  name:string
  sku:string
  qty_milli:number
  unit:string
  amount:number
  at_time:string
  status:string
}
interface Batch {
  id:string
  ref?:string
  action:string
  started_at:string
  operator:string
  units:number
  amount:number
  status:string
  lines:BatchLine[]
  active:number
}
const emit=defineEmits<{changed:[]}>()
const selected=shallowRef<Batch>()
const item=shallowRef<Scan>()
const status=ref('')
const barcode=ref('')
const count=ref(1)
const code=ref('')
const packs=ref(1)
const tag=ref('')
const input=ref<HTMLInputElement>()
const list=useList<Batch>('devices/scans',()=>({...storeQuery(),status:status.value}))
const {working,perform,reason}=useAction()
const actions:Record<string,string>={count:'移动盘点',sale:'收银',hold:'挂单'}
const sources={item:'商品码',pack:'包装条码',scale:'秤签'}
function scan() {
  item.value=undefined
  perform(async()=>{
    item.value=await scanBarcode(barcode.value,count.value)
    emit('changed')
  })
}
function show(r?:Batch) {
  perform(async()=>{
    selected.value=r?await get<Batch>(doc('devices/scans',r.id),storeQuery())
      :await post<Batch>('devices/scans',{...storeForm(),action:'hold'})
    code.value=''
    packs.value=1
    tag.value='扫码 '+selected.value.id.slice(-5)
    refreshStatus()
    if(!r) list.refresh()
  })
}
async function change(operation:string,body:object) {
  selected.value=await post<Batch>(doc('devices/scans',selected.value!.id,operation),{...storeForm(),...body})
  list.refresh()
  emit('changed')
}
function append() {
  perform(async()=>{
    await change('append',{barcode:code.value,count:packs.value})
    code.value=''
    packs.value=1
    await nextTick()
    input.value?.focus()
  },true)
}
function finish() {
  perform(async()=>{
    await change('finish',{action:'hold',name:tag.value})
    notify('已转入收银台挂单',selected.value!.ref)
  },true)
}
</script>

<template>
  <form class="tools" @submit.prevent="scan">
    <input v-model.trim="barcode" type="search" placeholder="扫码查询商品或秤签" required>
    <label class="field-inline">码数 <input class="times" type="number" v-model.number="count" min="1" required></label>
    <button class="btn" :disabled="working">读码</button>
    <span class="grow"/>
    <button class="btn-primary" type="button" @click="show()" :disabled="working"><ScanBarcode :size="16"/>新建连续扫描</button>
  </form>
  <div v-if="item" class="pad scan-summary">
    <span class="tag">{{ sources[item.source] }}</span><strong>{{ item.name }}</strong><span class="mono">{{ item.sku }}</span>
    <span>{{ qty(item.qty_milli) }} {{ item.unit }}　×　{{ money(item.price,currency,true) }}</span>
    <strong class="price">{{ money(item.amount,currency,true) }}</strong>
  </div>
  <div class="tools">
    <h2>连续扫描</h2>
    <select v-model="status" aria-label="扫描状态">
      <option value="">全部状态</option><option value="open">采集中</option><option value="done">已转单</option>
    </select>
  </div>
  <RecordSet :source="list" v-slot="{items}" label="没有扫描批次" hint="新建连续扫描，可将同批商品交给前台结账">
    <table class="grid-table">
      <thead><tr><th>批号 / 开始时间</th><th>操作人</th><th>用途</th><th>关联单据</th><th class="num">金额</th><th>状态</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><DocRef :code="r.id" link @open="show(r)"/><span class="aux">{{ stamp(r.started_at) }}</span></td>
        <td>{{ r.operator }}</td><td>{{ actions[r.action] }}</td><td class="mono">{{ r.ref||'—' }}</td><td class="num">{{ money(r.amount,currency) }}</td>
        <td><span :class="r.status==='open'?'tag orange':'tag green'">{{ r.status==='open'?'采集中':'已转单' }}</span></td>
        <td><button class="btn-link" @click="show(r)">{{ r.status==='open'?'继续扫描':'查看' }}</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="selected" title="连续扫描" :subtitle="selected.id" size="lg" :error="reason" @close="selected=undefined">
    <div class="stack">
      <form class="tools compact" v-if="selected.status==='open'" @submit.prevent="append">
        <input ref="input" class="grow" v-model.trim="code" placeholder="扫描下一件商品" required autofocus>
        <label class="field-inline">码数 <input class="times" v-model.number="packs" type="number" min="1" required></label>
        <button class="btn" :disabled="working">追加</button>
      </form>
      <div class="grid-wrap line" v-if="selected.lines.length">
        <table class="grid-table">
          <thead><tr><th>序号</th><th>时间</th><th>商品 / 原码</th><th class="num">数量</th><th class="num">金额</th><th></th></tr></thead>
          <tbody><tr v-for="r in selected.lines" :key="r.id" :class="{cancelled:r.status!=='ok'}">
            <td>{{ r.sequence }}</td><td>{{ timeOf(r.at_time,true) }}</td><td>{{ r.name }}<span class="aux mono">{{ r.raw }}</span></td>
            <td class="num">{{ qty(r.qty_milli) }} {{ r.unit }}</td><td class="num">{{ money(r.amount,currency) }}</td>
            <td><span v-if="r.status!=='ok'">已撤</span>
              <button v-else-if="selected.status==='open'" class="btn-link" :disabled="working" @click="perform(()=>change('remove',{sequence:r.sequence}),true)">撤行</button>
            </td>
          </tr></tbody>
        </table>
      </div>
      <div class="row-between"><span>有效 {{ selected.active }} 行</span><strong class="price-big">{{ money(selected.amount,currency,true) }}</strong></div>
      <template v-if="selected.status==='open'">
        <label class="field">挂单标记<input v-model.trim="tag"></label>
        <p v-if="!shift" class="warning">收银台尚未开班，可保留此批次，开班后再转单。</p>
      </template>
      <p v-else>已转{{ actions[selected.action] }}　<span class="mono">{{ selected.ref }}</span></p>
    </div>
    <template #actions>
      <button class="btn" @click="selected=undefined">关闭</button>
      <button v-if="selected.status==='open'" class="btn-primary" :disabled="working||!selected.active||!shift" @click="finish">转收银挂单</button>
      <RouterLink v-else-if="selected.action==='hold'" to="/pos?holds=1" class="btn-primary">前往收银台</RouterLink>
    </template>
  </Modal>
</template>

<style scoped>
.times { width:84px }
.scan-summary { display:flex; align-items:center; gap:15px; flex-wrap:wrap; background:var(--mist) }
.cancelled { color:var(--quiet); text-decoration:line-through }
</style>
