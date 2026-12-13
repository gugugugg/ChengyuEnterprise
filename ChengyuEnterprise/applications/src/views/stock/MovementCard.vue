<script setup lang="ts">
import { Printer } from 'lucide-vue-next'
import { money, qty, quantitySign, stamp, shortDate } from '@/core/format'
import { warehouseName, depotCurrency } from '@/core/station'
import { useRead } from '@/core/lists'
import { printSheets } from '@/core/paper'
import { doc } from '@/core/rpc'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import DocRef from '@/shared/DocRef.vue'
import { type StockMovement, type TraceItem, movementLabel, valuation, byWarehouse } from './stock'

const props = defineProps<{id:string}>()
defineEmits<{close:[]}>()
const {data:row, error, loading, refresh} = useRead<StockMovement & {lots:TraceItem[]}>(
  () => doc('stock/movements',props.id),
)
function paper() {
  const r = row.value!
  printSheets({
    title: movementLabel(r.kind)+' · 库存联',
    meta: [r.id+'　'+warehouseName(r.warehouse_id)+'　'+stamp(r.created_at),
      r.sku+'　'+r.name+'　'+quantitySign(r.delta_milli)+r.unit, '关联单据　'+r.ref],
    columns: ['货位','批号','效期','数量','成本'],
    rows: r.lots.map(i => [i.bin,i.batch,shortDate(i.expires),qty(i.qty_milli),money(i.cost,depotCurrency.value)]),
    after: ['结余　'+qty(r.balance_milli)+r.unit, '经办　'+r.operator+'　　　　复核　　　　　　　　　签收'],
  })
}
</script>

<template>
  <Modal title="出入库明细" :subtitle="id" size="lg" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="row" class="stack-wide">
        <div class="row-between wrap">
          <div><h3>{{ row.name }}</h3><DocRef :code="row.sku" label="货号"/></div>
          <div class="price-big" :class="row.delta_milli<0?'warning':'accent'">
            {{ quantitySign(row.delta_milli) }} <small>{{ row.unit }}</small>
          </div>
        </div>
        <dl class="detail-grid three">
          <div><dt>仓库</dt><dd>{{ warehouseName(row.warehouse_id) }}</dd></div>
          <div><dt>业务类型</dt><dd>{{ movementLabel(row.kind) }}</dd></div>
          <div><dt>结余</dt><dd>{{ qty(row.balance_milli) }} {{ row.unit }}</dd></div>
          <div><dt>经办</dt><dd>{{ row.operator }}</dd></div>
          <div><dt>入账时间</dt><dd>{{ stamp(row.created_at) }}</dd></div>
          <div><dt>成本金额</dt><dd>{{ money(valuation(row.delta_milli,row.cost),depotCurrency,true) }}</dd></div>
          <div><dt>关联单据</dt><dd><DocRef :code="row.ref"/></dd></div>
          <div class="span-2"><dt>原因</dt><dd>{{ row.reason || '—' }}</dd></div>
        </dl>
        <div class="grid-wrap line" v-if="row.lots.length">
          <table class="grid-table small">
            <thead><tr><th>批号</th><th>货位</th><th>到期日</th><th class="num">成本</th><th class="num">数量</th></tr></thead>
            <tbody>
              <tr v-for="l in row.lots" :key="l.position">
                <td>
                  <RouterLink v-if="byWarehouse()" class="btn-link" :to="{path:'/warehouse/lots',query:{id:l.lot_id}}">
                    {{ l.batch }}
                  </RouterLink>
                  <DocRef v-else :code="l.batch"/>
                </td>
                <td class="mono">{{ l.bin }}</td>
                <td class="timestamp">{{ shortDate(l.expires) }}</td>
                <td class="num">{{ money(l.cost,depotCurrency) }}</td>
                <td class="num">{{ qty(l.qty_milli) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" :disabled="!row" @click="paper"><Printer :size="16"/>打印库存联</button>
      <button class="btn-primary" @click="$emit('close')">完成</button>
    </template>
  </Modal>
</template>
