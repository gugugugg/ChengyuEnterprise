<script setup lang="ts">
import { computed, ref } from 'vue'
import { CopyPlus, Trash2 } from 'lucide-vue-next'
import { useAction, notify } from '@/core/notices'
import { post } from '@/core/rpc'
import { depot, depots, depotId, operator } from '@/core/station'
import { entries } from '@/core/labels'
import { qty } from '@/core/format'
import { useList } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import StepQty from '@/shared/StepQty.vue'
import RecordSet from '@/shared/RecordSet.vue'
import { type Stock, type Lot, depotForm, findStock } from './stock'
import { type DispatchItem, type Hold, type Transfer, channels } from './outbound'
import { lotDetail, lotQuery } from './quality'
import ProductPicker from './ProductPicker.vue'

const props = defineProps<{reservation?:boolean;sku?:string}>()
const emit = defineEmits<{close:[];created:[id:string]}>()
const {perform,working,reason} = useAction()
const destinations = computed(() => depots.value.filter(d=>d.id!==depotId.value))
const destination = ref(destinations.value[0]?.id)
const reference = ref('')
const courier = ref('')
const notes = ref('')
const channel = ref('group')
const hours = ref(24)
const rows = ref<DispatchItem[]>([])
const choosing = ref<DispatchItem>()
const lots = useList<Lot>('stock/lots',()=>lotQuery(choosing.value?.stock.sku||''),{
  enabled:()=>!!choosing.value,size:15,
})
let uid = 1
function add(product:Stock, separate=false) {
  const same = rows.value.find(r=>r.stock.sku===product.sku && !r.lot)
  if (same && !separate) same.qty_milli += 1000
  else rows.value.unshift({key:uid++,stock:product,qty_milli:1000})
}
function choose(row:DispatchItem) {
  choosing.value = row
  lots.search.value = ''
  lots.find()
}
function assign(lot?:Lot) {
  choosing.value!.lot = lot
  choosing.value = undefined
}
function over(row:DispatchItem) {
  const all = rows.value.filter(r=>r.stock.sku===row.stock.sku)
  if (all.reduce((n,r)=>n+r.qty_milli,0)>row.stock.available_milli) return true
  if (!row.lot) return false
  return all.filter(r=>r.lot?.id===row.lot?.id).reduce((n,r)=>n+r.qty_milli,0)>row.lot.qty_milli
}
function submit() {
  perform(async () => {
    const conflict = rows.value.find(over)
    if (conflict) throw new Error(conflict.stock.name+' 累计数量高于本仓或指定批次的可用量')
    const lines = rows.value.map(r=>({sku:r.stock.sku,qty_milli:r.qty_milli,lot_id:r.lot?.id}))
    if (props.reservation) {
      const result = await post<Hold[]>('stock/reservations',{
        ...depotForm(),ref:reference.value.trim(),channel:channel.value,valid_hours:hours.value,lines,
      })
      notify('预留已生效', result.length+' 项商品')
      emit('created',result[0].ref)
    } else {
      const result = await post<Transfer>('stock/transfer',{
        ...depotForm(),to_warehouse_id:destination.value,reference:reference.value.trim(),
        courier:courier.value.trim(),notes:notes.value.trim(),lines,
      })
      notify('调拨已发出',result.id)
      emit('created',result.id)
    }
  },true)
}
if (props.sku) perform(async ()=>add(await findStock(props.sku!)),true)
</script>

<template>
  <Modal
    size="xl" drawer :title="reservation?'新建预留':'调拨出库'"
    :subtitle="depot.name+' · '+operator" :submit="reservation?'确认预留':'确认出库'"
    :disabled="!rows.length || (reservation&&!reference.trim())" :pending="working" :error="reason"
    @submit="submit" @close="emit('close')"
  >
    <div class="stack-wide">
      <div class="form-grid three">
        <label v-if="reservation" class="field">
          <span>业务渠道</span>
          <select v-model="channel">
            <option v-for="item in entries(channels).filter(e=>e.key!=='web')" :key="item.key" :value="item.key">{{ item.label }}</option>
          </select>
        </label>
        <label v-else class="field">
          <span class="required">调入仓</span>
          <select v-model="destination" required>
            <option v-for="d in destinations" :key="d.id" :value="d.id">{{ d.name }} · {{ d.id }}</option>
          </select>
        </label>
        <label class="field">
          <span :class="{required:reservation}">{{ reservation?'预留单据号':'外部单号' }}</span>
          <input v-model="reference" :required="reservation" :placeholder="reservation?'如团购合同号':'选填'">
        </label>
        <label v-if="reservation" class="field">
          <span>预留期限</span>
          <select v-model="hours">
            <option :value="0">长期保留</option>
            <option v-for="n in [1,2,4,8,12,24,48,72,168]" :key="n" :value="n">{{ n }} 小时</option>
          </select>
        </label>
        <label class="field" v-else>
          <span>承运方</span>
          <input v-model="courier" placeholder="车次、承运公司或司机">
        </label>
        <label class="field span-all" v-if="!reservation">
          <span>调拨备注</span>
          <input v-model="notes" placeholder="调拨原因、交货地点等">
        </label>
      </div>
      <ProductPicker repeated @choose="add"/>
      <div v-if="!rows.length" class="empty-state">
        <p>扫码或搜索添加商品</p>
        <small>{{ reservation?'确认预留后减少可用库存。':'支持按批次发出同一商品。' }}</small>
      </div>
      <div v-else class="grid-wrap line">
        <table class="grid-table">
          <thead>
            <tr><th>商品 / 规格</th><th>主货位</th><th class="num">可用</th><th v-if="!reservation">出库批次</th>
              <th>{{ reservation?'预留量':'调拨量' }}</th><th>单位</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="(r,i) in rows" :key="r.key">
              <td><div class="main-item">{{ r.stock.name }}</div><span class="aux">{{ r.stock.sku }} · {{ r.stock.size }}</span></td>
              <td class="mono">{{ r.stock.bin }}</td>
              <td class="num" :class="{warning:over(r)}">{{ qty(r.stock.available_milli) }}</td>
              <td v-if="!reservation">
                <button type="button" class="btn-link" @click="choose(r)">{{ r.lot?.batch || '自动分配' }}</button>
                <span v-if="r.lot" class="aux">{{ r.lot.bin }} · {{ qty(r.lot.qty_milli) }}</span>
              </td>
              <td><StepQty v-model="r.qty_milli" :weighted="!!r.stock.weighted" :label="r.stock.sku+'数量'"/></td>
              <td>{{ r.stock.unit }}</td>
              <td>
                <div class="row-tight">
                  <button v-if="!reservation" class="btn-icon" type="button" title="同货号另起一行" @click="add(r.stock,true)">
                    <CopyPlus :size="16"/>
                  </button>
                  <button class="btn-icon" type="button" title="移除" @click="rows.splice(i,1)"><Trash2 :size="16"/></button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <template #leading><span class="subtle">共 {{ rows.length }} 行</span></template>
  </Modal>
  <Modal v-if="choosing" title="指定出库批次" :subtitle="choosing.stock.name" size="lg" @close="choosing=undefined">
    <div class="stack">
      <div class="row-between wrap">
        <input v-model="lots.search.value" placeholder="筛选生产批号">
        <button class="btn-link" @click="assign()">恢复自动分配</button>
      </div>
      <RecordSet :source="lots" v-slot="{items}" compact>
        <table class="grid-table small">
          <thead><tr><th>生产批号</th><th>货位</th><th>效期</th><th class="num">结余</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="item in items" :key="item.id">
              <td>{{ item.batch }}</td>
              <td class="mono">{{ item.bin }}</td>
              <td class="nowrap">{{ lotDetail(item) }}</td>
              <td class="num">{{ qty(item.qty_milli) }} {{ item.unit }}</td>
              <td><button class="btn-link" @click="assign(item)">选择</button></td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </div>
  </Modal>
</template>
