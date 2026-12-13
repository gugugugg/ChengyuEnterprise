<script setup lang="ts">
import { computed,ref } from 'vue'
import { doc,post } from '@/core/rpc'
import { type Profile,type AccountEntry } from '@/core/club'
import { storeForm } from '@/core/catalog'
import { refreshStatus,today } from '@/core/station'
import { payments } from '@/core/labels'
import { notify,useAction } from '@/core/notices'
import { amountStep,toMinor,money,numeric } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{mode:string;person:Profile}>()
const emit=defineEmits<{close:[];saved:[entry:AccountEntry]}>()
const {perform,working,reason}=useAction()
const names:Record<string,string>={topup:'储值充值',cashout:'储值退款',adjust:'调整积分'}
const credit=props.mode==='topup'
const points=props.mode==='adjust'
const title=names[props.mode]
const unit=props.person.currency
const value=ref('')
const method=ref('cash')
const expiry=ref('')
const note=ref('')
const reference=ref('')
const estimate=computed(()=>{
  if (points) return numeric(props.person.points+Number(value.value))
  return money(props.person.balance+(credit?1:-1)*toMinor(value.value,unit),unit,true)
})
function submit() {
  perform(async()=>{
    const data=points?{
      delta:Number(value.value),expiry:expiry.value||undefined,ref:reference.value||undefined,
    }:{
      amount:toMinor(value.value,unit),method:method.value,reference:reference.value||undefined,
    }
    const result=await post<AccountEntry>(doc('members',props.person.id,points?'points':props.mode),{
      ...storeForm(),...data,reason:note.value.trim(),
    })
    notify(title+'成功',props.person.name+' · 余额 '+(points?numeric(result.balance)+' 分':money(result.balance,unit,true)))
    emit('saved',result)
    if (!points) refreshStatus().catch(()=>{})
  },true)
}
</script>

<template>
  <Modal
    :title="title" :subtitle="person.name+' · '+person.id" :submit="title"
    :disabled="!Number(value)||(!credit&&!note.trim())" :pending="working" :error="reason"
    @close="emit('close')" @submit="submit"
  >
    <div class="stack-wide">
      <div class="row-between wrap">
        <span>{{ points?'当前积分':'当前储值余额' }}</span>
        <b class="price">{{ points?numeric(person.points):money(person.balance,unit,true) }}</b>
      </div>
      <template v-if="points">
        <label class="field">
          <span class="required">积分变动</span><input v-model="value" type="number" step="1" placeholder="增加为正，扣减为负" required autofocus>
        </label>
        <label v-if="Number(value)>0" class="field">
          <span>积分有效至</span><input v-model="expiry" type="date" :min="today">
        </label>
      </template>
      <template v-else>
        <label class="field">
          <span class="required">{{ credit?'实收金额':'实退金额' }} · {{ unit }}</span>
          <input v-model="value" type="number" :step="amountStep(unit)" :min="amountStep(unit)" required autofocus>
        </label>
        <div class="actions" v-if="credit">
          <button v-for="n in (unit==='JPY'?[1000,2000,5000,10000]:[50,100,200,500])"
            :key="n" class="btn" type="button" @click="value=String(n)">{{ n }}</button>
        </div>
        <div class="option-group">
          <label class="option" v-for="k in ['cash','card','wallet']" :key="k">
            <input v-model="method" type="radio" :value="k">{{ payments[k] }}
          </label>
        </div>
      </template>
      <label class="field" v-if="points || credit">
        <span>关联单据</span><input v-model.trim="reference" placeholder="选填">
      </label>
      <label v-if="!credit" class="field">
        <span class="required">经办原因</span><textarea v-model="note" rows="2" required/>
      </label>
      <p class="notch row-between"><span>{{ title }}后预计余额</span><b>{{ estimate }}</b></p>
    </div>
  </Modal>
</template>
