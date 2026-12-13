<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { Download, Printer } from 'lucide-vue-next'
import { readPages, type Query } from '@/core/rpc'
import { useAction } from '@/core/notices'
import { depot, depotCurrency, today } from '@/core/station'
import { saveRows, type ColumnSpec } from '@/core/export'
import { printSheets } from '@/core/paper'
import { joinText, qty, numeric, money, fromMinor, quantitySign } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import Pager from '@/shared/Pager.vue'
import { movementLabel, type StockMovement, valuation } from './stock'

interface Summary {
  sku:string
  name:string
  unit:string
  movements:number
  increase:number
  decrease:number
  closing:number
  cost:number
}
const props = defineProps<{query:Query}>()
defineEmits<{close:[]}>()
const {perform,reason,working} = useAction()
const lines = shallowRef<Summary[]>([])
const processed = ref(0)
const page = ref(1)
const size = ref(30)
const controller = new AbortController()
const group = computed(() => lines.value.slice((page.value-1)*size.value,page.value*size.value))
const selection = computed(() => joinText([
  depot.value.name, String(props.query.date || '全期间'), movementLabel(String(props.query.kind || '全部业务')),
  String(props.query.sku||props.query.q||''), String(props.query.ref||''), String(props.query.operator||'')
]))
const columns: ColumnSpec<Summary>[] = [
  ['货号',r=>r.sku],['商品',r=>r.name],['单位',r=>r.unit],['流水数',r=>r.movements],
  ['首笔前结余',r=>opening(r)/1000],['入库',r=>r.increase/1000],['出库',r=>r.decrease/1000],
  ['末笔后结余',r=>r.closing/1000],['成本变动',r=>fromMinor(r.cost,depotCurrency.value)],
]

function opening(row: Summary) {
  return row.closing + row.decrease - row.increase
}
function aggregate() {
  perform(async () => {
    const map = new Map<string,Summary>()
    for await (const result of readPages<StockMovement>('stock/movements', props.query, controller.signal)) {
      for (const r of result.items) {
        const entry = map.get(r.sku) || {
          sku:r.sku,name:r.name,unit:r.unit,movements:0,increase:0,decrease:0,
          closing:r.balance_milli,cost:0,
        }
        entry.movements++
        if (r.delta_milli > 0) entry.increase += r.delta_milli
        else entry.decrease -= r.delta_milli
        entry.cost += valuation(r.delta_milli,r.cost)
        map.set(r.sku, entry)
      }
      processed.value += result.items.length
    }
    lines.value = Array.from(map.values()).sort((a,b) => a.sku.localeCompare(b.sku))
  },true)
}
function print() {
  printSheets({
    title:'商品收发汇总',
    meta: [selection.value, '统计 '+processed.value+' 笔　　共 '+lines.value.length+' 个品种'],
    columns:columns.map(x=>x[0]),
    rows:lines.value.map(row => columns.map(([,field])=>String(field(row)))),
    after: ['理货员　　　　　　　　　仓库主管　　　　　　　　　复核'],
  })
}
onMounted(aggregate)
onBeforeUnmount(() => controller.abort())
</script>

<template>
  <Modal size="xl" title="收发汇总" :subtitle="selection" :error="reason" @close="$emit('close')">
    <div class="stack">
      <div class="row-between wrap">
        <span>已汇总 {{ numeric(processed) }} 笔流水 · {{ numeric(lines.length) }} 个品种</span>
        <span class="subtle body-small">数量按商品单位，成本按 {{ depotCurrency }} 列示</span>
      </div>
      <div v-if="working" class="empty-state">正在汇总…</div>
      <div v-else class="grid-wrap line">
        <table class="grid-table small">
          <thead>
            <tr>
              <th>商品 / 单位</th><th class="num">流水数</th><th class="num">首笔前结余</th>
              <th class="num">入库</th><th class="num">出库</th><th class="num">净变动</th>
              <th class="num">末笔后结余</th><th class="num">成本变动</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in group" :key="r.sku">
              <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }} · {{ r.unit }}</span></td>
              <td class="num">{{ numeric(r.movements) }}</td>
              <td class="num">{{ qty(opening(r)) }}</td>
              <td class="num accent">{{ qty(r.increase) }}</td>
              <td class="num warning">{{ qty(r.decrease) }}</td>
              <td class="num">{{ quantitySign(r.increase-r.decrease) }}</td>
              <td class="num weight">{{ qty(r.closing) }}</td>
              <td class="num">{{ money(r.cost,depotCurrency) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <Pager v-if="lines.length" v-model="page" v-model:size="size" :total="lines.length" compact/>
    </div>
    <template #actions>
      <button class="btn" :disabled="!lines.length" @click="print"><Printer :size="16"/>打印</button>
      <button class="btn-primary" :disabled="!lines.length" @click="saveRows('收发汇总_'+today,columns,lines)">
        <Download :size="16"/>导出汇总
      </button>
    </template>
  </Modal>
</template>
