<script setup lang="ts">
import { computed, ref } from 'vue'
import { Download, Search } from 'lucide-vue-next'
import { get, post } from '@/core/rpc'
import { useAction, notify } from '@/core/notices'
import { warehouseName, operator } from '@/core/station'
import { qty, stamp, shortDate } from '@/core/format'
import { saveSheet } from '@/core/export'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import {
  type BatchTrace, type BatchLine, type Recall, condition, qualityTerms,
} from './quality'

const props = defineProps<{batch?:string;sku?:string}>()
const emit = defineEmits<{close:[];changed:[]}>()
const {perform,working,reason} = useAction()
const action = useAction()
const batch = ref(props.batch || '')
const sku = ref(props.sku || '')
const result = ref<BatchTrace>()
const chosen = ref('')
const comment = ref('')
const recalling = ref(false)
const codes = computed(() => {
  const map = new Map<string,string>()
  for (const lot of result.value?.lots || []) map.set(lot.sku,lot.name)
  return Array.from(map.entries())
})
const lots = computed(() => (result.value?.lots || []).filter(r=>!chosen.value||r.sku===chosen.value))
const sales = computed(() => (result.value?.sold || []).filter(r=>!chosen.value||r.sku===chosen.value))
const remaining = computed(() => lots.value.reduce((sum,r)=>sum+r.qty_milli,0))
const sold = computed(() => sales.value.reduce((sum,r)=>sum+Math.abs(r.qty_milli),0))
const targets = computed(() => lots.value.filter(r=>r.qty_milli && r.status!=='recalled'))
const affected = computed(() => {
  const sourceLines = new Map<string,BatchLine>()
  for (const lot of targets.value) {
    const key = [lot.warehouse_id,lot.sku,lot.supplier_id,lot.batch].join('/')
    sourceLines.set(key, lot)
  }
  const perSite = new Map<string,number>()
  for (const item of sourceLines.values()) {
    const key = item.warehouse_id
    perSite.set(key, (perSite.get(key)||0)+item.qty_milli)
  }
  return Array.from(perSite.entries())
})
function lookup() {
  const exact = sku.value.trim()
  perform(async () => {
    result.value = undefined
    result.value = await get<BatchTrace>('stock/trace',{batch:batch.value.trim(),sku:exact})
    chosen.value = exact || (codes.value.length===1 ? codes.value[0][0] : '')
  },true)
}
function submit() {
  action.perform(async () => {
    const record = await post<Recall>('stock/recall',{
      batch:result.value!.batch,sku:chosen.value,reason:comment.value.trim(),operator:operator.value,
    })
    emit('changed')
    recalling.value = false
    notify('已登记跨仓召回',record.logs.length+' 个批次，合计 '+qty(record.total_milli))
    comment.value = ''
    lookup()
  },true)
}
function exportReport() {
  saveSheet('追溯_'+result.value!.batch, ['仓库','货号','商品','批号','批次号','来源','状态','供应商','余量','货位','效期'], lots.value.map(r => [
    r.warehouse_id,r.sku,r.name,r.batch,r.id,r.receipt,condition(r.status),r.supplier_id,
    r.qty_milli/1000,r.bin,r.expires,
  ]))
}
if (batch.value) lookup()
</script>

<template>
  <Modal size="xl" title="跨仓追溯" subtitle="按生产批号查询各仓结余和门店销售记录" :error="reason" @close="emit('close')">
    <div class="stack-wide">
      <form class="tools compact" @submit.prevent="lookup">
        <label class="field-inline">批号<input v-model.trim="batch" required autofocus placeholder="生产批号"></label>
        <label class="field-inline">货号<input v-model.trim="sku" placeholder="留空查全部货号"></label>
        <button class="btn-primary" :disabled="working || !batch"><Search :size="15"/>查询</button>
      </form>
      <div class="empty-state" v-if="!result || working">{{ working?'正在追溯…':'请输入生产批号' }}</div>
      <template v-else>
        <div class="row-between wrap">
          <div class="row wrap">
            <DocRef :code="result.batch" label="批号"/>
            <select v-if="codes.length>1" v-model="chosen" aria-label="选择追溯商品">
              <option value="">全部 {{ codes.length }} 个商品</option>
              <option v-for="[code,name] in codes" :key="code" :value="code">{{ code }} · {{ name }}</option>
            </select>
          </div>
          <div class="row">
            <span>现存 <b>{{ qty(remaining) }}</b></span>
            <span>已售 <b>{{ qty(sold) }}</b></span>
          </div>
        </div>
        <div v-if="!lots.length" class="notch">找不到该批号对应的库存。</div>
        <div v-else class="grid-wrap line">
          <table class="grid-table small">
            <thead><tr><th>仓库</th><th>商品</th><th>货位</th><th>状态</th><th>到期日</th><th>来源</th><th class="num">结余</th></tr></thead>
            <tbody>
              <tr v-for="r in lots" :key="r.id">
                <td class="nowrap">{{ warehouseName(r.warehouse_id) }}</td>
                <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }}</span></td>
                <td class="mono">{{ r.bin }}</td>
                <td><StateTag :value="r.status" :terms="qualityTerms"/></td>
                <td class="timestamp">{{ shortDate(r.expires) }}</td>
                <td class="mono">{{ r.receipt }}</td>
                <td class="num">{{ qty(r.qty_milli) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <h3>销售去向 · {{ sales.length }}</h3>
        <div v-if="sales.length" class="grid-wrap line">
          <table class="grid-table small">
            <thead><tr><th>销售单据</th><th>时间</th><th>货号</th><th>批次号</th><th class="num">数量</th></tr></thead>
            <tbody>
              <tr v-for="(r,i) in sales" :key="i">
                <td><DocRef :code="r.ref"/></td>
                <td class="timestamp">{{ stamp(r.created_at) }}</td>
                <td class="mono">{{ r.sku }}</td>
                <td class="mono">{{ r.lot_id }}</td>
                <td class="num">{{ qty(Math.abs(r.qty_milli)) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="subtle">暂无关联门店销售。</p>
      </template>
    </div>
    <template #actions>
      <button class="btn" :disabled="!lots.length" @click="exportReport"><Download :size="15"/>导出批次</button>
      <span class="grow"/>
      <span v-if="codes.length>1 && !chosen" class="gloss">办理召回前请先选择商品</span>
      <button class="btn-danger" :disabled="!chosen || !targets.length" @click="recalling=true">办理跨仓召回</button>
    </template>
  </Modal>
  <Modal
    v-if="recalling && result" title="确认跨仓召回" :subtitle="result.batch+' · '+chosen"
    size="sm" submit="确认召回" danger :pending="action.working.value"
    :disabled="!comment.trim()" :error="action.reason.value" @submit="submit" @close="recalling=false"
  >
    <div class="stack-wide">
      <p class="notch warn">本次将停止以下仓库中该批号商品的出库。已售商品另行办理退货。</p>
      <div class="stack">
        <div v-for="[warehouse,count] in affected" :key="warehouse" class="row-between">
          <span>{{ warehouseName(warehouse) }}</span><b>{{ qty(count) }}</b>
        </div>
      </div>
      <label class="field">
        <span class="required">召回依据</span>
        <textarea v-model="comment" required rows="3" placeholder="质量通知编号、原因和处理意见"/>
      </label>
    </div>
  </Modal>
</template>
