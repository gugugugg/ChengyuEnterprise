<script setup lang="ts">
import { reactive } from 'vue'
import { type Enterprise, type BankOrder, accounts } from '@/core/mall'
import { issue } from '@/core/district'
import { today } from '@/core/station'
import { units } from '@/core/format'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{record:Enterprise}>()
const emit=defineEmits<{close:[];submitted:[]}>()
const entry=reactive({
  currency:props.record.base_currency,channel:props.record.collector,reference:'',
  account_name:props.record.name,bank:'',branch:'',valid_from:today.value,valid_to:'',memo:'',
})
const {perform,working,reason}=useAction()
function apply(){
  perform(async()=>{
    const result=await issue<BankOrder>('mall/tenants/'+props.record.id+'/accounts',{
      ...entry,valid_to:entry.valid_to||undefined,
    })
    notify('收款指示已转会计复核',result.id)
    emit('submitted')
  },true)
}
</script>

<template>
  <Modal title="申请收款指示" :subtitle="record.name" :pending="working" :error="reason"
    submit="送交复核" @close="emit('close')" @submit="apply">
    <div class="form-grid">
      <label class="field"><span>收款方式</span>
        <select v-model="entry.channel">
          <option v-for="(label,k) in accounts" :key="k" :value="k">{{label}}</option>
        </select>
      </label>
      <label class="field"><span>收款币种</span>
        <select v-model="entry.currency">
          <option v-for="(label,k) in units" :key="k" :value="k">{{label}} · {{k}}</option>
        </select>
      </label>
      <label class="field span-all"><span class="required">收款户名</span><input v-model.trim="entry.account_name" required></label>
      <label class="field span-all"><span class="required">账号或收款凭据</span>
        <input v-model.trim="entry.reference" required autofocus>
      </label>
      <label class="field"><span>开户行</span><input v-model.trim="entry.bank"></label>
      <label class="field"><span>支行名称</span><input v-model.trim="entry.branch"></label>
      <label class="field"><span>生效日</span><input type="date" v-model="entry.valid_from" required></label>
      <label class="field"><span>最后使用日</span><input type="date" v-model="entry.valid_to" :min="entry.valid_from"></label>
      <label class="field span-all"><span>申请附言</span><textarea v-model.trim="entry.memo" rows="2"></textarea></label>
    </div>
  </Modal>
</template>
