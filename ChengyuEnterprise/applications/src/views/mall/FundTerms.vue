<script setup lang="ts">
import { reactive } from 'vue'
import { type Fund } from '@/core/bursar'
import { amountStep, fromMinor, toMinor } from '@/core/format'
import { currency } from '@/core/station'
import { useAction, notify } from '@/core/notices'
import { issue } from '@/core/district'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{fund?:Fund}>()
const emit=defineEmits<{close:[];saved:[]}>()
const record=props.fund
const fees=record?.specification
const draft=reactive({
  name:record?.name||'',source:record?.source||'',bank:record?.bank||'',
  opening:fromMinor(record?.opening||0,currency.value),protected:fromMinor(record?.protected||0,currency.value),
  fixed:fromMinor(fees?.fixed||0,currency.value),fee_bp:fees?.fee_bp||0,
  min_pay:fromMinor(fees?.min_pay||0,currency.value),max_pay:fromMinor(fees?.max_pay||0,currency.value),
  minimum:fromMinor(fees?.minimum||0,currency.value),maximum:fromMinor(fees?.maximum||0,currency.value),
  delay:fees?.delay||0,
})
const fields={
  protected:'留底金额',fixed:'每笔固定费',minimum:'最低手续费',maximum:'最高手续费',
  min_pay:'单笔起付额',max_pay:'单笔上限',
}
const {perform,working,reason}=useAction()
function save(){
  perform(async()=>{
    const terms=Object.fromEntries((Object.keys(fields) as (keyof typeof fields)[]).map(k=>[k,toMinor(draft[k],currency.value)]))
    const path=record?'mall/funds/'+record.id+'/terms':'mall/funds'
    const identity=record?{}:{name:draft.name,source:draft.source,bank:draft.bank,opening:toMinor(draft.opening,currency.value)}
    const fund=await issue<Fund>(path,{...terms,...identity,fee_bp:draft.fee_bp,delay:draft.delay})
    notify(record?'专户约定已更改':'专户已开立',fund.id)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal :title="record?'调整专户约定':'登记专户'" :subtitle="record?.name||'出纳　·　'+currency"
    :submit="record?'保存约定':'开立专户'" :pending="working" :error="reason" @submit="save" @close="emit('close')">
    <div class="form-grid">
      <template v-if="!record">
        <label class="field"><span class="required">专户名称</span><input v-model.trim="draft.name" required autofocus></label>
        <label class="field"><span class="required">开户行</span><input v-model.trim="draft.bank" required></label>
        <label class="field"><span class="required">付款账号</span><input v-model.trim="draft.source" required></label>
        <label class="field"><span class="required">初始余额 · {{currency}}</span>
          <input v-model="draft.opening" type="number" :step="amountStep(currency)" required>
        </label>
      </template>
      <label v-for="(label,k) in fields" :key="k" class="field"><span>{{label}} · {{currency}}</span>
        <input type="number" v-model="draft[k]" min="0" :step="amountStep(currency)" required>
      </label>
      <label class="field"><span>费率 · 万分之</span><input type="number" min="0" step="1" v-model="draft.fee_bp" required></label>
      <label class="field"><span>结算工作日数</span><input type="number" min="0" step="1" v-model="draft.delay" required></label>
      <p class="subtle span-all">不限定时上限填零。手续费按固定费加比例费后套用上下限。</p>
    </div>
  </Modal>
</template>
