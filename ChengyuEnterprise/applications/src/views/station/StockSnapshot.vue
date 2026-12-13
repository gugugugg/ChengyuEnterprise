<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { ArrowLeftRight, Camera } from 'lucide-vue-next'
import { copyOperation,exchangeStates,adjustments,type Snapshot,type Conflict } from '@/core/exchange'
import { storeQuery,type Product } from '@/core/catalog'
import { warehouseName,shop } from '@/core/station'
import { qty,quantityInput,milli,stamp } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import { useList } from '@/core/lists'
import { doc } from '@/core/rpc'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import StateTag from '@/shared/StateTag.vue'
import ProductLookup from '@/shared/ProductLookup.vue'

const emit=defineEmits<{changed:[]}>()
const conflicts=ref(false)
const state=ref('open')
const sku=ref('')
const stock=useList<Snapshot>('sync/stock',()=>({...storeQuery(),sku:sku.value.trim()}),{enabled:()=>!conflicts.value})
const issues=useList<Conflict>('sync/stock/conflicts',()=>({...storeQuery(),state:state.value}),{enabled:conflicts})
const recording=ref(false)
const all=ref(false)
const product=shallowRef<Product>()
const comparing=ref(false)
const correcting=shallowRef<Snapshot>()
const count=ref('')
const selected=shallowRef<Conflict>()
const method=ref('add')
const {working,reason,perform}=useAction()
const depotName=computed(()=>warehouseName(shop.value.warehouse_id))
function begin() {
  product.value=undefined
  all.value=false
  reason.value=''
  recording.value=true
}
function capture() {
  perform(async()=>{
    const result=await copyOperation<{items:number}>('stock/checkpoint',{
      skus:all.value?undefined:[product.value!.sku],
    })
    recording.value=false
    notify('实存基准已建立',result.items+' 项商品')
    if(all.value) sku.value=''
    else sku.value=product.value!.sku
    stock.refresh()
  },true)
}
function edit(r:Snapshot) {
  correcting.value=r
  count.value=quantityInput(r.central_milli)
  reason.value=''
}
function correct() {
  perform(async()=>{
    await copyOperation('stock/central',{sku:correcting.value!.sku,on_hand_milli:milli(count.value)})
    notify('总部抄存数已调整',correcting.value!.name)
    correcting.value=undefined
    stock.refresh()
  },true)
}
async function reconcile() {
  const result=await copyOperation<{changes:Conflict[];total:number}>('stock/reconcile',{
    skus:sku.value.trim()?[sku.value.trim()]:undefined,
  })
  const pending=result.changes.filter(r=>r.state==='open').length
  notify('库存对比完成','已合并 '+(result.total-pending)+' 项，待裁决 '+pending+' 项')
  if(pending) {
    state.value='open'
    conflicts.value=true
  } else stock.refresh()
  emit('changed')
}
function open(r:Conflict) {
  selected.value=r
  count.value=quantityInput(r.local_milli)
  method.value=r.suggestion<0?'stocktake':'add'
  reason.value=''
}
function decide() {
  perform(async()=>{
    const result=await copyOperation<Conflict>(doc('stock/conflicts',selected.value!.id,'resolve'),{
      method:method.value,qty_milli:method.value==='stocktake'?milli(count.value):undefined,
    })
    notify('库存裁决已生效',result.sku+'　'+qty(result.qty_milli))
    selected.value=undefined
    issues.refresh()
    emit('changed')
  },true)
}
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="!conflicts" @click="conflicts=false">抄送记录</button>
      <button :aria-pressed="conflicts" @click="conflicts=true">库存冲突</button>
    </div>
    <select v-if="conflicts" v-model="state" aria-label="冲突状态"><option value="open">待处理</option><option value="closed">已裁决</option><option value="">全部状态</option></select>
    <input v-else type="search" v-model="sku" placeholder="商品货号">
    <span class="grow"/>
    <template v-if="!conflicts">
      <button class="btn" @click="begin"><Camera :size="16"/>建立基准</button>
      <button class="btn-primary" @click="comparing=true" :disabled="!stock.total.value"><ArrowLeftRight :size="16"/>对比并合并</button>
    </template>
  </div>
  <p class="scope-note">{{ depotName }}　·　按库存实存数核对，含已预留和待验商品</p>
  <RecordSet v-if="!conflicts" :source="stock" v-slot="{items}" label="尚无对应库存基准">
    <table class="grid-table">
      <thead><tr><th>商品</th><th>抄送时间</th><th class="num">基准数</th><th class="num">门店当前</th><th class="num">总部当前</th><th class="num">门店 − 总部</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.sku">
        <td>{{ r.name }}<span class="aux">{{ r.sku }} · {{ r.unit }}</span></td><td>{{ stamp(r.observed_at) }}</td>
        <td class="num">{{ qty(r.baseline_milli) }}</td><td class="num">{{ qty(r.current_milli) }}</td>
        <td class="num">{{ qty(r.central_milli) }}</td><td class="num" :class="{warning:r.current_milli!==r.central_milli}">{{ qty(r.current_milli-r.central_milli) }}</td>
        <td><button class="btn-link" @click="edit(r)">总部修正</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else :source="issues" v-slot="{items}" label="暂无符合条件的库存冲突">
    <table class="grid-table">
      <thead><tr><th>货号 / 发现时间</th><th class="num">基准</th><th class="num">门店</th><th class="num">总部</th><th class="num">合并建议</th><th>状态</th><th>处理方式</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td>{{ r.sku }}<span class="aux">{{ stamp(r.created_at) }}</span></td><td class="num">{{ qty(r.baseline_milli) }}</td>
        <td class="num">{{ qty(r.local_milli) }}</td><td class="num">{{ qty(r.hub_milli) }}</td><td class="num">{{ qty(r.suggestion) }}</td>
        <td><StateTag :value="r.state" :terms="exchangeStates"/></td>
        <td>{{ r.solution?adjustments[r.solution]+'　'+qty(r.qty_milli):'—' }}</td>
        <td><button class="btn-link" v-if="r.state==='open'" @click="open(r)">处理冲突</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="recording" title="建立库存基准" :subtitle="depotName" submit="确认抄送" :error="reason" :pending="working"
    :disabled="!all&&!product" @submit="capture" @close="recording=false">
    <div class="stack">
      <div class="row-wide">
        <label class="field-inline"><input type="radio" v-model="all" :value="false">指定商品</label>
        <label class="field-inline"><input type="radio" v-model="all" :value="true">全仓商品</label>
      </div>
      <ProductLookup v-if="!all" v-model="product" all/>
      <p class="subtle">以当前门店实存数作为差量基准，并保留总部已有抄存数。再次抄送将覆盖原基准。</p>
    </div>
  </Modal>
  <Modal v-if="correcting" title="总部修正" :subtitle="correcting.name" size="sm" submit="保存总部数"
    :pending="working" :error="reason" @submit="correct" @close="correcting=undefined">
    <div class="stack">
      <label class="field">实存数（{{ correcting.unit }}）<input v-model="count" type="number" min="0" :step="correcting.unit==='kg'?0.001:1" required></label>
      <p class="subtle">先登记总部实存数。执行合并后再更新门店实存数。</p>
    </div>
  </Modal>
  <Ask v-if="comparing" title="对比并合并库存" :subtitle="depotName" submit="开始合并" :operation="reconcile" @close="comparing=false">
    <p>将 {{ sku.trim()||'所有已抄送商品' }} 的可合并变化记入库存。冲突项保留原数量并转入待处理。</p>
  </Ask>
  <Modal v-if="selected" title="处理库存冲突" :subtitle="selected.sku" submit="应用裁决" :pending="working" :error="reason" @submit="decide" @close="selected=undefined">
    <div class="stack">
      <dl class="detail-grid three">
        <div><dt>基准</dt><dd>{{ qty(selected.baseline_milli) }}</dd></div>
        <div><dt>门店</dt><dd>{{ qty(selected.local_milli) }}</dd></div>
        <div><dt>总部</dt><dd>{{ qty(selected.hub_milli) }}</dd></div>
      </dl>
      <label class="field">合并方式<select v-model="method" aria-label="合并方式">
        <option v-for="(label,k) in adjustments" :key="k" :value="k" :disabled="k==='add'&&selected.suggestion<0">{{ label }}</option>
      </select></label>
      <label v-if="method==='stocktake'" class="field">重新实盘数量<input v-model="count" type="number" min="0" step="0.001" required></label>
      <p v-else class="row-between">合并后的实存数
        <strong>{{ qty(method==='office'?selected.hub_milli:method==='local'?selected.local_milli:selected.suggestion) }}</strong>
      </p>
    </div>
  </Modal>
</template>
