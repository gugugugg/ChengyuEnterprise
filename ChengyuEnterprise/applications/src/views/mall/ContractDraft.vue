<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { type Tariff, type LeaseBook, type Contract } from '@/core/mall'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { currency } from '@/core/station'
import { money, percent, amountStep, fromMinor, toMinor } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{lease:LeaseBook;parent?:Contract}>()
const emit=defineEmits<{close:[];done:[contract:Contract]}>()
const {data,error}=useRead<{plans:Tariff[]}>('mall/plans',current())
const {working,perform,reason}=useAction()
const plan=ref(props.parent?.plan||'F01')
const profile=ref(props.parent?.profile||'current')
const first=ref(props.parent?.starts||props.lease.starts)
const last=ref(props.parent?.ends||props.lease.ends||'')
const reference=ref(props.parent?.reference||'')
const memo=ref('')
const group=ref(String(props.parent?.terms.billing_group||''))
const selected=computed(()=>data.value?.plans.find(t=>t.code===plan.value))
const steps:Record<string,string>={
  commission_bp:'扣率',hold_bp:'留存比例',service_bp:'服务费率',top_up_bp:'补扣率',
}
const fees:Record<string,string>={monthly_fee:'月费',minimum:'最低扣款',minimum_sales:'月保底营业额'}
const days:Record<string,string>={payment_days:'账期天数',hold_days:'留存天数',month_day:'结算日'}
const details=ref<Record<string,string|number>>({})
if(props.parent){
  for(const [field,value] of Object.entries(props.parent.terms)){
    if(typeof value!=='number')continue
    if(field in steps)details.value[field]=value/100
    else if(field in fees)details.value[field]=fromMinor(value,currency.value)
    else if(field in days)details.value[field]=value
  }
}
function save(){
  perform(async()=>{
    const terms:Record<string,string|number>={}
    for(const [k,val] of Object.entries(details.value)){
      if(val==='')continue
      if(k in fees)terms[k]=toMinor(val,currency.value)
      else if(k in steps)terms[k]=Math.round(Number(val)*100)
      else terms[k]=Number(val)
    }
    if(group.value)terms.billing_group=group.value
    const url=props.parent?'mall/contracts/'+props.parent.id+'/amend':'mall/leases/'+props.lease.id+'/contracts'
    const record=await issue<Contract>(url,{
      plan:plan.value,profile:profile.value,starts:first.value,ends:last.value||undefined,
      reference:reference.value||undefined,terms,memo:memo.value,
    })
    notify('合同已送签',record.reference+' · 第 '+record.revision+' 版')
    emit('done',record)
  },true)
}
</script>

<template>
  <Modal :title="parent?'修订合约':'拟定合约'" :subtitle="lease.trade_name+' · '+lease.unit" size="xl"
    submit="送签" :pending="working" :error="reason||error" @close="emit('close')" @submit="save">
    <div class="split-fields">
      <div class="stack">
        <label class="field"><span>合同号</span><input v-model.trim="reference" placeholder="留空随单编列"></label>
        <div class="form-grid">
          <label class="field"><span>生效日</span><input v-model="first" type="date" :min="lease.starts" required></label>
          <label class="field"><span>截止日</span><input v-model="last" type="date" :min="first"></label>
          <label class="field"><span>计费方案</span><select v-model="plan" required>
            <option v-for="t in data?.plans" :key="t.code" :value="t.code">{{t.code}} · {{t.title}}</option>
          </select></label>
          <label class="field"><span>机型</span><select v-model="profile">
            <option value="current">现行收款机</option><option value="classic">老式柜机</option>
          </select></label>
        </div>
        <dl v-if="selected" class="slip-rows">
          <dt>方案扣率</dt><dd>{{percent(selected.commission_bp)}}</dd>
          <dt>方案留存</dt><dd>{{percent(selected.hold_bp)}}　{{selected.hold_days}} 天</dd>
          <dt>账期</dt><dd>{{selected.delay}} 天</dd>
          <dt>最低费用</dt><dd>{{money(selected.minimum,currency,true)}}</dd>
        </dl>
        <label class="field"><span>条款说明</span><textarea v-model.trim="memo" rows="3"></textarea></label>
      </div>
      <div class="stack">
        <div><h3>补充条款</h3>
          <p class="gloss">{{parent?'未指定的项目沿用上版约定。':'未指定的项目按所选方案计费。'}}</p>
        </div>
        <label class="field"><span>计租组</span><input v-model.trim="group" placeholder="同商户合并保底时使用"></label>
        <div class="form-grid">
          <label v-for="(title,key) in steps" :key="key" class="field"><span>{{title}} %</span>
            <input type="number" step="0.01" v-model="details[key]">
          </label>
          <label v-for="(title,key) in fees" :key="key" class="field"><span>{{title}} · {{currency}}</span>
            <input type="number" :step="amountStep(currency)" v-model="details[key]">
          </label>
          <label v-for="(title,key) in days" :key="key" class="field"><span>{{title}}</span>
            <input type="number" v-model="details[key]">
          </label>
        </div>
      </div>
    </div>
  </Modal>
</template>
