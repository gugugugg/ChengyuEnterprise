<script setup lang="ts">
import { ref,computed } from 'vue'
import { Plus,Trash2 } from 'lucide-vue-next'
import { type ExpenseDetail,type Cost } from '@/core/expenses'
import { storeForm } from '@/core/catalog'
import { post,doc } from '@/core/rpc'
import { currency,today,operator,shop } from '@/core/station'
import { money,fromMinor,toMinor,amountStep } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{types:Cost[];source?:ExpenseDetail}>()
const emit=defineEmits<{close:[];saved:[value:ExpenseDetail]}>()
const person=ref(props.source?.applicant||operator.value)
const dept=ref(props.source?.dept||'')
const payee=ref(props.source?.payee||'')
const purpose=ref(props.source?.purpose||'')
const date=ref(props.source?.incurred||today.value)
const {perform,working,reason}=useAction()
function fresh() {
  return {type:props.types[0]?.code||'transport',detail:'',ref:'',amount:''}
}
const rows=ref(props.source?.lines.map(l=>({
  type:l.type,ref:l.ref||'',detail:l.detail||'',amount:fromMinor(l.amount,currency.value),
}))||[fresh()])
const total=computed(()=>rows.value.reduce((n,r)=>n+toMinor(r.amount,currency.value),0))
function submit() {
  perform(async()=>{
    const path=props.source?doc('finance/expenses',props.source.id,'amend'):'finance/expenses'
    const receipt=await post<ExpenseDetail>(path,{
      ...storeForm(),applicant:person.value,dept:dept.value,incurred:date.value,purpose:purpose.value,
      payee:payee.value||person.value,lines:rows.value.map(r=>({...r,amount:toMinor(r.amount,currency.value)})),
    })
    notify('报支申请已提交',receipt.id)
    emit('saved',receipt)
  },true)
}
</script>

<template>
  <Modal size="lg" :title="source?'修改报支单':'新建报支单'" :subtitle="shop.name" submit="提交申请"
    :pending="working" :disabled="!total" :error="reason" @submit="submit" @close="emit('close')">
    <div class="stack-wide">
      <p class="notch warn" v-if="source?.rejection">{{ source.rejection }}</p>
      <div class="form-grid">
        <label class="field">费用日期<input type="date" :disabled="!!source" v-model="date" required></label>
        <label class="field">部门<input required v-model.trim="dept" :disabled="!!source" autofocus></label>
        <label class="field">申请人<input required :disabled="!!source" v-model.trim="person"></label>
        <label class="field">收款人<input :disabled="!!source" v-model.trim="payee" placeholder="同申请人"></label>
        <label class="field span-all">费用用途<input required v-model.trim="purpose"></label>
      </div>
      <div class="row-between">
        <h3>费用明细 · {{ currency }}</h3><button type="button" class="btn" @click="rows.push(fresh())"><Plus :size="15"/>增加明细</button>
      </div>
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>费用项目</th><th>单据号</th><th>说明</th><th class="num">金额</th><th></th></tr></thead>
          <tbody><tr v-for="(l,i) in rows" :key="i">
            <td><select v-model="l.type" aria-label="费用项目"><option v-for="t in types" :key="t.code" :value="t.code">{{ t.name }}</option></select></td>
            <td><input class="text-field" v-model.trim="l.ref" aria-label="单据号"></td>
            <td><input class="text-field" v-model.trim="l.detail" aria-label="说明"></td>
            <td class="num"><input class="qty-field" aria-label="金额" type="number" v-model="l.amount" :step="amountStep(currency)" :min="amountStep(currency)" required></td>
            <td class="fit"><button type="button" class="btn-icon" aria-label="移除明细" :disabled="rows.length===1" @click="rows.splice(i,1)"><Trash2 :size="15"/></button></td>
          </tr></tbody>
        </table>
      </div>
    </div>
    <template #leading><strong>合计　{{ money(total,currency,true) }}</strong></template>
  </Modal>
</template>
