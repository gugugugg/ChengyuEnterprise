<script setup lang="ts">
import { ref } from 'vue'
import { current, issue } from '@/core/district'
import { type Contract, period, progress, termNames } from '@/core/mall'
import { amountStep, money, percent, toMinor } from '@/core/format'
import { currency, today } from '@/core/station'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import SlipData from '@/shared/SlipData.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];revise:[contract:Contract]}>()
const path='mall/contracts/'+props.id
const {data:r,loading,error,refresh}=useRead<Contract>(path,current())
const {working,perform,reason}=useAction()
const action=ref('')
const date=ref(today.value)
const sales=ref('')
const refunds=ref('')
const tax=ref('')
const guess=ref<{totals:Record<string,number>}>()
const names:Record<string,string>={net:'销售净额',basis:'扣点基数',fee:'扣点',service:'服务费',retention:'留存',payable:'货款'}
function estimate(){
  perform(async()=>{
    const day={date:date.value,sales:toMinor(sales.value,currency.value),refunds:toMinor(refunds.value,currency.value),
      tax:toMinor(tax.value,currency.value)}
    guess.value=await issue(path+'/estimate',{days:[day]})
  },true)
}
function sign(memo:string){
  perform(async()=>{
    const doc=await issue<Contract>(path+'/review',{action:action.value,memo})
    notify(progress[doc.status][0],doc.reference)
    action.value=''
    emit('changed')
    await refresh()
  },true)
}
</script>

<template>
  <Modal size="lg" :title="r?.trade_name||'合同'" :subtitle="r?.reference" :pending="working" :error="action?'':reason" @close="emit('close')">
    <AsyncState :loading="loading&&!r" :error="error" @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <div class="row-tight"><StateTag :value="r.status" :terms="progress"/>第 {{r.revision}} 版 · {{r.plan}}</div>
          <span>{{period(r.starts,r.ends)}}</span>
        </div>
        <dl class="paper-band dark">
          <div><dt>扣率</dt><dd>{{percent(Number(r.effective.commission_bp))}}</dd></div>
          <div><dt>留存</dt><dd>{{percent(Number(r.effective.hold_bp))}}</dd></div>
          <div><dt>账期</dt><dd>{{r.effective.payment_days}} <span>天</span></dd></div>
          <div><dt>留存期</dt><dd>{{r.effective.hold_days}} <span>天</span></dd></div>
        </dl>
        <details class="record"><summary>执行条款</summary><SlipData :data="r.effective" :fields="termNames"/></details>
        <p v-if="r.note" class="gloss">{{r.prepared}}　{{r.note}}</p>
        <h3>单日试算 · {{currency}}</h3>
        <form class="stack" @submit.prevent="estimate" @input="guess=undefined">
          <div class="form-grid">
            <label class="field"><span>营业日</span><input type="date" v-model="date" required></label>
            <label class="field"><span>销售额</span><input type="number" v-model="sales" :step="amountStep(currency)" required></label>
            <label class="field"><span>退款</span><input type="number" v-model="refunds" :step="amountStep(currency)"></label>
            <label class="field"><span>税额</span><input type="number" v-model="tax" :step="amountStep(currency)"></label>
          </div>
          <div><button type="submit" class="btn" :disabled="working">试算货款</button></div>
        </form>
        <dl v-if="guess" class="slip-rows">
          <template v-for="(label,k) in names" :key="k"><dt>{{label}}</dt><dd>{{money(guess.totals[k],currency,true)}}</dd></template>
        </dl>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r?.status==='draft'">
        <button class="btn" @click="action='return'">退回</button>
        <button class="btn-primary" @click="action='approve'">签约</button>
      </template>
      <button v-else-if="r" class="btn-primary" @click="emit('revise',r)">修订合约</button>
    </template>
  </Modal>
  <OfficeNote v-if="action" :title="action==='approve'?'签署合同':'退回合同'" :subtitle="r?.reference"
    :error="reason" :pending="working" @save="sign" @close="action='';reason=''"/>
</template>
