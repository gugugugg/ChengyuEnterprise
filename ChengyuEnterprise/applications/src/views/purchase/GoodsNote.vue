<script setup lang="ts">
import { ref, computed } from 'vue'
import { Printer } from 'lucide-vue-next'
import { doc } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { shortDate, stamp, money, qty } from '@/core/format'
import { warehouseName } from '@/core/station'
import { printSheets } from '@/core/paper'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import { qualityTerms, condition } from '../stock/quality'
import { byWarehouse } from '../stock/stock'
import MovementCard from '../stock/MovementCard.vue'
import type { Purchase,Receipt } from './purchase'

const props=defineProps<{id:string;order?:Purchase}>()
defineEmits<{close:[]}>()
const {data:note,refresh,error,loading}=useRead<Receipt>(doc('receipts',props.id))
const parent=useRead<Purchase>(()=>doc('purchases',note.value?.purchase_id||''),{},()=>!props.order&&!!note.value)
const order=computed(()=>props.order||parent.data.value)
const flow=ref('')

function print() {
  const n=note.value!
  const p=order.value!
  printSheets({
    title:'采购入库单',
    meta:[
      n.id+'　'+stamp(n.created_at)+'　'+warehouseName(n.warehouse_id),
      p.supplier_name+'　采购单 '+p.id+'　运单 '+(n.waybill||'—'),
    ],
    columns:['商品','单位','实收','拒收','批号','到期日','状态','金额'],
    rows:n.lines.map(r=>[
      r.name,r.unit,qty(r.qty_milli),qty(r.rejected_milli),r.batch,shortDate(r.expires),
      condition(r.condition),money(r.amount,p.currency),
    ]),
    after:['实收金额 '+money(n.accepted_cost,p.currency,true)+'　拒收金额 '+money(n.rejected_cost,p.currency,true),
      '经办 '+n.operator+'　　　　承运人签收　　　　　　　　　复核'],
  })
}
</script>

<template>
  <Modal size="xl" title="采购入库单" :subtitle="id" @close="$emit('close')">
    <AsyncState
      :loading="loading||parent.loading.value" :error="error||parent.error.value"
      @retry="refresh();parent.refresh()"
    >
      <div v-if="note && order" class="stack-wide">
        <dl class="detail-grid three">
          <div><dt>采购订单</dt><dd>{{ note.purchase_id }}</dd></div>
          <div><dt>供货方</dt><dd>{{ order.supplier_name }}</dd></div>
          <div><dt>仓库</dt><dd>{{ warehouseName(note.warehouse_id) }}</dd></div>
          <div><dt>验收人</dt><dd>{{ note.operator }}</dd></div>
          <div><dt>收货时间</dt><dd>{{ stamp(note.created_at) }}</dd></div>
          <div><dt>运单号</dt><dd>{{ note.waybill || '—' }}</dd></div>
          <div v-if="note.carrier"><dt>承运方</dt><dd>{{ note.carrier }}</dd></div>
          <div v-if="note.ref"><dt>送货单号</dt><dd>{{ note.ref }}</dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table small">
            <thead>
              <tr><th>商品</th><th>生产批号</th><th>效期</th><th>初始状态</th><th class="num">实收</th>
                <th class="num">拒收</th><th class="num">实收金额</th><th>库存</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in note.lines" :key="r.position">
                <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }} · {{ r.unit }}</span></td>
                <td>{{ r.batch }}</td>
                <td class="timestamp">{{ shortDate(r.expires) }}</td>
                <td><StateTag v-if="r.qty_milli" :value="r.condition" :terms="qualityTerms"/><span v-else>—</span></td>
                <td class="num">{{ qty(r.qty_milli) }}</td>
                <td class="num">{{ qty(r.rejected_milli) }}<span v-if="r.reason" class="aux">{{ r.reason }}</span></td>
                <td class="num">{{ money(r.amount,order.currency) }}</td>
                <td><button v-if="r.movement_id" class="btn-link" @click="flow=r.movement_id">流水</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="row-between wrap">
          <span>拒收金额　{{ money(note.rejected_cost,order.currency,true) }}</span>
          <span>实收金额　<b class="price">{{ money(note.accepted_cost,order.currency,true) }}</b></span>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <RouterLink v-if="byWarehouse()" class="btn-link" :to="{path:'/warehouse/lots',query:{receipt:id}}">查看入库批次</RouterLink>
      <span class="grow"/>
      <button class="btn" :disabled="!order || !note" @click="print"><Printer :size="16"/>打印入库单</button>
      <button class="btn-primary" @click="$emit('close')">完成</button>
    </template>
  </Modal>
  <MovementCard v-if="flow" :id="flow" @close="flow=''"/>
</template>
