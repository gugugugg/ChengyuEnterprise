<script setup lang="ts">
import { ref } from 'vue'
import { ArrowRight, Printer, SlidersHorizontal, Waypoints } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { money, qty, stamp, shortDate, quantitySign } from '@/core/format'
import { depot, depotCurrency } from '@/core/station'
import { useAction } from '@/core/notices'
import { printSheets } from '@/core/paper'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import StockChange from './StockChange.vue'
import Replenish from './Replenish.vue'
import MovementCard from './MovementCard.vue'
import {
  type Stock, type Lot, type StockMovement, byWarehouse, depotQuery, findStock,
  statusText, movementLabel, valuation,
} from './stock'

const props = defineProps<{item: Stock}>()
const emit = defineEmits<{close:[];changed:[]}>()
const {perform} = useAction()
const product = ref(props.item)
const movement = ref('')
const tab = ref('forecast')
const change = ref<'threshold'|'loss'|'count'>()
const tabs = [
  {code:'forecast', name:'补货建议'},
  {code:'lots', name:'批次余额'},
  {code:'movement', name:'出入库流水'},
]
const query = () => ({...depotQuery(),sku:product.value.sku})
const lots = useList<Lot>('stock/lots',query, {size:10, enabled:() => tab.value === 'lots'})
const flows = useList<StockMovement>('stock/movements',query,{size:10,enabled:() => tab.value === 'movement'})

function saved() {
  change.value = undefined
  perform(async () => {
    product.value = await findStock(product.value.sku)
    lots.refresh()
    flows.refresh()
    emit('changed')
  })
}

function paper() {
  const r = product.value
  printSheets({
    title: '单品库存卡',
    meta: [depot.value.name, r.sku+'　'+r.name+'　'+r.barcode, statusText(r)],
    columns: ['主货位','账面','可用','预留','冻结','补货点','单位成本'],
    rows: [[r.bin, qty(r.on_hand_milli),qty(r.available_milli),qty(r.reserved_milli),
      qty(r.blocked_milli),qty(r.reorder_milli),money(r.cost,depotCurrency.value,true)]],
    after: ['最近一次盘点　'+stamp(r.last_counted),'复核人　　　　　　　　　　库管员'],
  })
}
</script>

<template>
  <Modal
    drawer size="lg" :title="product.name"
    :subtitle="depot.name+' · '+statusText(product)" @close="$emit('close')"
  >
    <template #extra><button class="btn-icon" title="打印库存卡" @click="paper"><Printer :size="18" /></button></template>
    <div class="stack-wide">
      <div class="row-between wrap">
        <div class="row wrap"><DocRef :code="product.sku" label="货号"/><DocRef :code="product.barcode" label="条码"/></div>
        <div class="row">
          <span class="tag" :class="product.active?'green':''">{{ product.active?'在售':'已停售' }}</span>
          <span class="tag" v-if="product.weighted">称重</span>
        </div>
      </div>
      <dl class="ribbon sheet">
        <div><dt>可用 · {{ product.unit }}</dt><dd class="accent">{{ qty(product.available_milli) }}</dd></div>
        <div><dt>账面</dt><dd>{{ qty(product.on_hand_milli) }}</dd></div>
        <div><dt>预留</dt><dd>{{ qty(product.reserved_milli) }}</dd></div>
        <div><dt>冻结</dt><dd>{{ qty(product.blocked_milli) }}</dd></div>
      </dl>
      <dl class="detail-grid three">
        <div><dt>主货位</dt><dd><code>{{ product.bin }}</code></dd></div>
        <div><dt>单位成本</dt><dd>{{ money(product.cost,depotCurrency,true) }}</dd></div>
        <div><dt>库存金额</dt><dd>{{ money(valuation(product.on_hand_milli,product.cost),depotCurrency,true) }}</dd></div>
        <div>
          <dt>补货点</dt>
          <dd class="row-tight">
            {{ qty(product.reorder_milli) }} {{ product.unit }}
            <button class="btn-link" @click="change='threshold'"><SlidersHorizontal :size="13"/>调整</button>
          </dd>
        </div>
        <div><dt>上次盘点</dt><dd>{{ stamp(product.last_counted) }}</dd></div>
        <div><dt>最近更新</dt><dd>{{ stamp(product.modified_at) }}</dd></div>
      </dl>
      <div class="tabs compact">
        <button v-for="t in tabs" :key="t.code" :aria-pressed="tab===t.code" @click="tab=t.code">{{ t.name }}</button>
      </div>
      <Replenish v-if="tab==='forecast'" :stock="product"/>
      <template v-if="tab==='lots'">
        <RecordSet :source="lots" label="暂无有余量的批次" compact v-slot="{items}">
          <table class="grid-table small">
            <thead><tr><th>批号</th><th>货位</th><th>入库日期</th><th>到期日</th><th>状态</th><th class="num">余量</th></tr></thead>
            <tbody>
              <tr v-for="lot in items" :key="lot.id">
                <td>
                  <RouterLink v-if="byWarehouse()" class="btn-link" :to="{path:'/warehouse/lots',query:{id:lot.id}}">{{ lot.batch }}</RouterLink>
                  <DocRef v-else :code="lot.batch" label="批号"/>
                </td>
                <td class="mono">{{ lot.bin }}</td>
                <td class="timestamp">{{ shortDate(lot.received_at) }}</td>
                <td class="timestamp">{{ shortDate(lot.expires) }}</td>
                <td><StateTag :value="lot.status"/></td>
                <td class="num">{{ qty(lot.qty_milli) }}</td>
              </tr>
            </tbody>
          </table>
        </RecordSet>
        <RouterLink v-if="byWarehouse()" class="btn-link" :to="{path:'/warehouse/lots',query:{sku:product.sku}}">
          查看所有批次<ArrowRight :size="15"/>
        </RouterLink>
      </template>
      <RecordSet v-if="tab==='movement'" :source="flows" label="还没有出入库变动" compact v-slot="{items}">
        <table class="grid-table small">
          <thead><tr><th>入账时间</th><th>业务类型</th><th>关联单据</th><th class="num">变动</th><th class="num">结余</th></tr></thead>
          <tbody>
            <tr v-for="m in items" :key="m.id" class="clickable" @click="movement=m.id">
              <td class="timestamp">{{ stamp(m.created_at) }}</td>
              <td class="nowrap">{{ movementLabel(m.kind) }}</td>
              <td><DocRef link :code="m.ref" @open="movement=m.id"/></td>
              <td class="num" :class="m.delta_milli>0?'success':'warning'">{{ quantitySign(m.delta_milli) }}</td>
              <td class="num">{{ qty(m.balance_milli) }}</td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </div>
    <template #actions>
      <RouterLink v-if="byWarehouse()" class="btn-muted" :to="{path:'/warehouse/transfers',query:{new:1,sku:product.sku}}">
        <Waypoints :size="16"/>调拨
      </RouterLink>
      <button class="btn" @click="change='loss'">报损</button>
      <button class="btn" @click="change='count'">盘点</button>
      <button class="btn-primary" @click="$emit('close')">完成</button>
    </template>
  </Modal>
  <MovementCard v-if="movement" :id="movement" @close="movement=''"/>
  <StockChange v-if="change" :mode="change" :stock="product" @saved="saved" @close="change=undefined" />
</template>

<style scoped>
.sheet { background: var(--light); border-radius: 9px }
</style>
