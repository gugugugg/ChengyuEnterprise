<script setup lang="ts">
import { computed,ref } from 'vue'
import { post } from '@/core/rpc'
import { useAction } from '@/core/notices'
import { depots,operator } from '@/core/station'
import { amountStep,fromMinor,money,qty,toMinor,numeric } from '@/core/format'
import { type Vendor } from './purchase'
import { type Plan,type PlanRow,planDoc,party } from './planning'
import Modal from '@/shared/Modal.vue'
import StepQty from '@/shared/StepQty.vue'
import VendorLookup from './VendorLookup.vue'

const props=defineProps<{plan:Plan;row:PlanRow}>()
const emit=defineEmits<{close:[];saved:[plan:Plan]}>()
const {working,reason,perform}=useAction()
const amount=ref(props.row.planned_milli)
const source=ref(props.row.source)
const from=ref(props.row.from_warehouse||'')
const date=ref(props.row.expected)
const note=ref(props.row.explanation||'')
const price=ref(fromMinor(props.row.price,props.plan.currency))
const vendor=ref<Vendor>()
const resetPrice=ref(false)
const unit=computed(()=>toMinor(price.value,props.plan.currency))
const usingBid=computed(()=>Boolean(vendor.value&&!resetPrice.value))
const packs=computed(()=>amount.value/props.row.pack_milli)
function save() {
  perform(async()=>{
    const supplier=vendor.value?.id||props.row.supplier
    const update={
      position:props.row.position,source:source.value,supplier,expected:date.value,
      from_warehouse:source.value==='purchase'?null:from.value,
      price:source.value==='purchase'&&!usingBid.value?unit.value:undefined,
      planned_milli:amount.value,explanation:note.value,
    }
    emit('saved',await post<Plan>(planDoc(props.plan,'edit'),{operator:operator.value,lines:[update]}))
  },true)
}
</script>

<template>
  <Modal :title="'调整 · '+row.name" :subtitle="row.sku+'　·　'+row.category" submit="保存调整"
    :pending="working" :error="reason" @close="$emit('close')" @submit="save">
    <div class="stack-wide">
      <dl class="detail-grid three">
        <div><dt>当前可用</dt><dd>{{ qty(row.available_milli) }} {{ row.unit }}</dd></div>
        <div><dt>计划内在途</dt><dd>{{ qty(row.incoming_milli) }}</dd></div>
        <div><dt>建议补货</dt><dd>{{ qty(row.suggested_milli) }}</dd></div>
      </dl>
      <div class="form-grid">
        <div class="field">
          <span>本次补货量（{{ row.unit }}）</span>
          <StepQty v-model="amount" :min="0" :weighted="!!row.detail.weighted" label="本次补货量"/>
          <small>每件 {{ qty(row.pack_milli) }} {{ row.unit }}，共 {{ numeric(packs) }} 件</small>
        </div>
        <label class="field">预计到货日<input v-model="date" type="date" required></label>
        <div class="span-all row-tight">
          <button class="btn" type="button" @click="amount=row.suggested_milli">使用建议量</button>
          <button class="btn" type="button" @click="amount+=row.pack_milli">增加一件</button>
          <button class="btn-link push" type="button" @click="amount=0">本次不补</button>
        </div>
        <label class="field">供应方式
          <select v-model="source" aria-label="供应方式"><option value="purchase">采购</option><option value="transfer">调拨</option></select>
        </label>
        <label v-if="source==='transfer'" class="field">调出仓
          <select v-model="from" required aria-label="调出仓">
            <option value="">请选择</option>
            <option v-for="w in depots.filter(d=>d.id!==plan.warehouse_id)" :key="w.id" :value="w.id">{{ w.name }}</option>
          </select>
        </label>
        <template v-else>
          <label class="field">拟购单价 · {{ plan.currency }}
            <input type="number" :step="amountStep(plan.currency)" min="0" required v-model="price" :disabled="usingBid">
          </label>
          <div class="field span-all">
            <span>更换供应商　<small>当前 {{ row.source==='purchase'?party(row):row.detail.supplier_name }}</small></span>
            <VendorLookup v-model="vendor"/>
            <label class="option" v-if="vendor"><input type="checkbox" v-model="resetPrice">手工覆盖协议报价</label>
          </div>
        </template>
        <label class="field span-all">调整说明<textarea v-model.trim="note" rows="2" placeholder="需求变化或调货原因"/></label>
      </div>
    </div>
    <template #leading>
      <span v-if="!amount">本行暂不下发</span>
      <strong v-else-if="source==='purchase'&&!usingBid">金额　{{ money(Math.round(amount*unit/1000),plan.currency,true) }}</strong>
    </template>
  </Modal>
</template>
