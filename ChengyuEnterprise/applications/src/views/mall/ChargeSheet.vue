<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { type Charge, type Fee, progress } from '@/core/bursar'
import { amountStep, money, toMinor } from '@/core/format'
import { currency, today } from '@/core/station'
import { notify, useAction } from '@/core/notices'
import { issue } from '@/core/district'
import OfficeNote from '@/shared/OfficeNote.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{entry?:Charge;fees:Fee[];tenant:string;target:string}>()
const emit=defineEmits<{close:[];saved:[]}>()
const draft=reactive({
  tenant:props.tenant,kind:'commission',reference:'',issued:today.value,due:today.value,
  direction:-1,amount:'',description:'',
})
const action=ref('')
const expense=computed(()=>props.fees.find(r=>r.code===(props.entry?.kind||draft.kind)))
const {perform,working,reason}=useAction()
function create(){
  perform(async()=>{
    const r=await issue<Charge>('mall/charges',{
      tenant:draft.tenant||undefined,target:props.target||undefined,kind:draft.kind,reference:draft.reference,
      issued:draft.issued,due:draft.due,amount:draft.direction*toMinor(draft.amount,currency.value),
      description:draft.description,
    })
    notify('费用申请已送审',r.id)
    emit('saved')
  },true)
}
function sign(memo:string){
  perform(async()=>{
    const r=await issue<Charge>('mall/charges/'+props.entry!.id+'/review',{action:action.value,memo})
    notify(action.value==='approve'?'费用调整已记账':'已退回费用申请',r.obligation||r.id)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal v-if="!entry" title="费用调整申请" :subtitle="target||'商户统账'" submit="送审" :pending="working"
    :error="reason" @close="emit('close')" @submit="create">
    <div class="form-grid">
      <label v-if="!target" class="field span-all"><span class="required">商户号</span>
        <input v-model.trim="draft.tenant" list="partners" required>
      </label>
      <label class="field"><span>费用</span>
        <select v-model="draft.kind"><option v-for="r in fees" :key="r.code" :value="r.code">{{r.name}}</option></select>
        <small>科目　{{expense?.account}}</small>
      </label>
      <label class="field"><span>依据文号</span><input v-model.trim="draft.reference"></label>
      <label class="field"><span>发生日</span><input type="date" v-model="draft.issued" required></label>
      <label class="field"><span>到期日</span><input type="date" v-model="draft.due" required></label>
      <label class="field"><span>调整方向</span>
        <select v-model="draft.direction"><option :value="-1">扣收</option><option :value="1">补付</option></select>
      </label>
      <label class="field"><span class="required">金额 · {{currency}}</span>
        <input type="number" v-model="draft.amount" :step="amountStep(currency)" :min="amountStep(currency)" required>
      </label>
      <label class="field span-all"><span class="required">调整事项</span>
        <textarea v-model.trim="draft.description" rows="3" required></textarea>
      </label>
    </div>
  </Modal>
  <Modal v-else title="费用调整" :subtitle="entry.id" @close="emit('close')">
    <div class="stack">
      <div class="row-between"><h3>{{entry.merchant}} · {{expense?.name}}</h3><StateTag :value="entry.state" :terms="progress"/></div>
      <dl class="detail-grid">
        <div><dt>{{entry.amount<0?'扣收':'补付'}}</dt><dd>{{money(Math.abs(entry.amount),currency,true)}}</dd></div>
        <div><dt>依据文号</dt><dd>{{entry.reference||'—'}}</dd></div>
        <div><dt>发生日 / 到期日</dt><dd>{{entry.issued}} / {{entry.due}}</dd></div>
        <div><dt>申请人</dt><dd>{{entry.applicant}}</dd></div>
        <div v-if="entry.target"><dt>指定应付单</dt><dd>{{entry.target}}</dd></div>
        <div v-if="entry.voucher"><dt>凭证号</dt><dd>{{entry.voucher}}</dd></div>
        <div class="span-all"><dt>调整事项</dt><dd>{{entry.description}}</dd></div>
        <div v-if="entry.reviewer" class="span-all"><dt>复核人　{{entry.reviewer}}</dt><dd>{{entry.response}}</dd></div>
      </dl>
    </div>
    <template v-if="entry.state==='submitted'" #actions>
      <button class="btn" @click="action='return'">退回</button>
      <button class="btn-primary" @click="action='approve'">核准记账</button>
    </template>
  </Modal>
  <OfficeNote v-if="entry&&action" :title="action==='approve'?'核准记账':'退回申请'" :subtitle="entry.id"
    :pending="working" :error="reason" @close="action=''" @save="sign"/>
</template>
