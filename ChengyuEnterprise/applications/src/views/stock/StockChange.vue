<script setup lang="ts">
import { computed, ref } from 'vue'
import { notify, useAction } from '@/core/notices'
import { depot, depotCurrency } from '@/core/station'
import { useList } from '@/core/lists'
import { post } from '@/core/rpc'
import { money, qty, quantitySign, milli, quantityInput, shortDate } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import { type Stock, type StockMovement, type Lot, depotForm, depotQuery, valuation } from './stock'

const props = defineProps<{stock:Stock;mode:'threshold'|'count'|'loss'}>()
const emit = defineEmits<{close:[]; saved:[]}>()
const {perform,reason,working} = useAction()
const stock = props.stock
const mode = props.mode
const labels = {
  threshold: {name:'修改补货点', quantity:'补货点', submit:'保存补货点'},
  count: {name:'单品盘点', quantity:'实盘总量', submit:'确认盘点'},
  loss: {name:'库存报损', quantity:'报损数量', submit:'确认报损'},
}[mode]
const value = ref(mode === 'loss' ? '' : quantityInput(mode === 'count' ? stock.on_hand_milli : stock.reorder_milli))
const note = ref('')
const options = mode === 'count' ? ['日常抽盘','复核差异','交接清点'] : ['破损','过期','运输损耗','样品消耗']
const lotId = ref('')
const lots = useList<Lot>('stock/lots', () => ({
  ...depotQuery(), sku:stock.sku, status:'available',
}), {enabled:mode==='loss',size:200})
const selectedLot = computed(() => lots.items.value.find(l => l.id === lotId.value))
const step = stock.weighted ? .001 : 1
const max = computed(() => mode === 'loss' ?
  Math.min(stock.available_milli, selectedLot.value?.qty_milli ?? Infinity) / 1000 : undefined)
const change = computed(() => mode === 'loss' ? -milli(value.value) : milli(value.value) - stock.on_hand_milli)
const cost = computed(() => valuation(change.value,stock.cost))

function save() {
  perform(async () => {
    const count = milli(value.value)
    const form = { ...depotForm(), sku: stock.sku, reason: note.value.trim() }
    if (mode === 'threshold') {
      await post('stock/threshold', {...form,reorder_milli:count})
      notify('补货点已更新',stock.name+' · '+qty(count)+stock.unit)
    } else {
      const fields = mode === 'count' ? {count_milli:count} : {qty_milli:count,lot_id:lotId.value||undefined}
      const result = await post<StockMovement>('stock/'+mode, {...form,...fields})
      notify(mode==='count' ? '盘点已入账' : '报损已入账', result.ref+' · 现存 '+qty(result.balance_milli)+stock.unit)
    }
    emit('saved')
  },true)
}
</script>

<template>
  <Modal
    :title="labels.name" :subtitle="depot.name+' · '+stock.sku"
    :submit="labels.submit" :pending="working" :error="reason"
    :danger="mode==='loss'" :disabled="mode!=='threshold' && !note.trim()"
    @submit="save" @close="$emit('close')"
  >
    <div class="stack-wide">
      <div class="stack-tight">
        <h3>{{ stock.name }}　<span class="subtle">{{ stock.size }}</span></h3>
        <dl class="detail-grid three">
          <div><dt>账面总量</dt><dd>{{ qty(stock.on_hand_milli) }} {{ stock.unit }}</dd></div>
          <div><dt>可用</dt><dd>{{ qty(stock.available_milli) }} {{ stock.unit }}</dd></div>
          <div><dt>预留 / 冻结</dt><dd>{{ qty(stock.reserved_milli) }} / {{ qty(stock.blocked_milli) }}</dd></div>
        </dl>
      </div>
      <label v-if="mode==='loss'" class="field">
        <span>扣减批次</span>
        <select v-model="lotId">
          <option value="">自动分配批次</option>
          <option v-for="lot in lots.items.value" :key="lot.id" :value="lot.id">
            {{ lot.batch }} · {{ lot.bin }} · {{ qty(lot.qty_milli) }} {{ stock.unit }} · 到期 {{ shortDate(lot.expires) }}
          </option>
        </select>
      </label>
      <label class="field">
        <span class="required">{{ labels.quantity }}</span>
        <span class="unit-input">
          <input
            v-model="value" required type="number" autofocus
            :step="step" :min="mode==='loss'?step:0" :max="max" placeholder="输入数量"
            @focus="($event.target as HTMLInputElement).select()"
          >
          <span>{{ stock.unit }}</span>
        </span>
        <small v-if="mode==='count'">实盘量应包括已预留和已冻结的商品。</small>
        <small v-else-if="mode==='threshold'">可用量降至补货点时，显示低库存提示。</small>
      </label>
      <template v-if="mode!=='threshold'">
        <div class="field">
          <label class="field-label" for="count-reason">{{ mode==='loss'?'报损原因':'盘点原因' }}</label>
          <input id="count-reason" v-model="note" required placeholder="填写原因或选择下方常用项">
          <div class="actions">
            <button v-for="item in options" :key="item" type="button" class="btn btn-small" @click="note=item">{{ item }}</button>
          </div>
        </div>
        <div class="row-between notch" :class="{warn:change<0}">
          <span>数量变动 <b>{{ quantitySign(change) }} {{ stock.unit }}</b></span>
          <span>预计成本变动 <b>{{ money(cost,depotCurrency,true) }}</b></span>
        </div>
      </template>
    </div>
  </Modal>
</template>
