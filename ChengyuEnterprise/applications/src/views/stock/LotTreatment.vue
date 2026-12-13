<script setup lang="ts">
import { ref } from 'vue'
import { useAction, notify } from '@/core/notices'
import { doc, post } from '@/core/rpc'
import { qty, milli, quantityInput } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import { type Lot, depotForm } from './stock'
import { condition, qualityTerms } from './quality'

const props = defineProps<{lot:Lot;dispose:boolean}>()
const emit = defineEmits<{saved:[];close:[]}>()
const {working,reason,perform} = useAction()
const count = ref(quantityInput(props.lot.qty_milli))
const memo = ref('')
const next = ref(props.lot.status==='available'?'inspect':'available')
function save() {
  perform(async () => {
    const action = props.dispose ? 'dispose' : 'condition'
    const data = props.dispose ? {qty_milli:milli(count.value)} : {status:next.value}
    await post(doc('stock/lots',props.lot.id,action),{
      ...depotForm(),...data,reason:memo.value.trim(),
    })
    notify(props.dispose ? '批次销毁已入账' : '已登记质检结果',props.lot.batch)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal
    :title="dispose?'登记批次销毁':'质检处理'"
    :subtitle="lot.name+' · '+lot.batch+' · '+lot.bin" :submit="dispose?'确认销毁':'登记结果'"
    :error="reason" :pending="working" :danger="dispose"
    :disabled="!memo.trim()" @submit="save" @close="$emit('close')"
  >
    <div class="stack-wide">
      <div class="row-between">
        <span>当前状态　{{ condition(lot.status) }}</span>
        <span>批存　{{ qty(lot.qty_milli) }} {{ lot.unit }}</span>
      </div>
      <label v-if="dispose" class="field">
        <span class="required">销毁数量</span>
        <span class="unit-input">
          <input v-model="count" type="number" step=".001" min=".001" :max="quantityInput(lot.qty_milli)" required>
          <span>{{ lot.unit }}</span>
        </span>
      </label>
      <label v-else class="field">
        <span>处理结果</span>
        <select v-model="next">
          <option v-for="([name],code) in qualityTerms" :key="code" :value="code" :disabled="code===lot.status">{{ name }}</option>
        </select>
        <small v-if="next==='recalled'">本次只处理当前库位的这一批次。全仓召回请从同批次跨仓追溯办理。</small>
      </label>
      <label class="field">
        <span class="required">{{ dispose?'销毁原因':'检验意见' }}</span>
        <textarea v-model="memo" required autofocus rows="3" placeholder="填写处理依据与现场情况"/>
      </label>
      <div v-if="dispose" class="notch warn">提交后按销毁量扣减库存，销毁后的实物无法重新放行。</div>
      <div v-else class="notch">{{ next==='available'?'放行后批次将可用于出库。':'此状态下批次不参与正常出库。' }}</div>
    </div>
  </Modal>
</template>
