<script setup lang="ts">
import { ref } from 'vue'
import { progress, activities, type ClaimLog } from '@/core/bursar'
import { current, issue } from '@/core/district'
import { amountStep, money, stamp, toMinor } from '@/core/format'
import { currency, today } from '@/core/station'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const path='mall/claims/'+props.id
const {data:r,loading,error,refresh}=useRead<ClaimLog>(path,current())
const owner=ref('')
const day=ref('')
const message=ref('')
const action=ref('')
const reduction=ref('0')
const attachment=ref('')
const {perform,working,reason}=useAction()
function start(key:string){
  action.value=key
  owner.value=r.value!.owner||''
  day.value=key==='decide'?today.value:r.value!.due_at
  reduction.value='0'
  message.value=attachment.value=''
}
function submit(){
  perform(async()=>{
    const body=action.value==='decide'
      ?{finding:message.value,date:day.value,deduction:toMinor(reduction.value,currency.value)}
      :{message:message.value,owner:owner.value,due:day.value}
    await issue(path+'/'+action.value,{...body,attachment:attachment.value})
    notify(action.value==='decide'?'异议已审结':'办理记录已补入',props.id)
    action.value=''
    await refresh()
    emit('changed')
  },true)
}
</script>

<template>
  <Modal title="商户异议" :subtitle="id" size="lg" drawer @close="emit('close')">
    <AsyncState :loading="loading&&!r" :error="error" @retry="refresh">
      <div v-if="r" class="stack">
        <div class="row-between wrap">
          <h3>{{r.tenant}} · {{r.category}}</h3>
          <StateTag :value="r.state" :terms="progress"/>
        </div>
        <dl class="paper-band">
          <div><dt>原额</dt><dd>{{money(r.document.amount,currency,true)}}</dd></div>
          <div><dt>争议</dt><dd>{{money(r.amount,currency,true)}}</dd></div>
          <div><dt>核减</dt><dd>{{money(r.deduction,currency,true)}}</dd></div>
          <div><dt>答复期限</dt><dd>{{r.due_at}}</dd></div>
        </dl>
        <dl class="detail-grid">
          <div><dt>应付单</dt><dd>{{r.obligation}}</dd></div>
          <div><dt>摘要</dt><dd>{{r.document.note}}</dd></div>
          <div><dt>登记</dt><dd>{{r.applicant}} · {{stamp(r.submitted)}}</dd></div>
          <div><dt>承办</dt><dd>{{r.owner||'待分派'}}</dd></div>
          <div v-if="r.closed"><dt>结案</dt><dd>{{r.resolution}} · {{r.closed}}</dd></div>
          <div v-if="r.voucher"><dt>核减凭证</dt><dd>{{r.voucher}}</dd></div>
        </dl>
        <h3>办理经过</h3>
        <div v-for="e in r.events" :key="e.event" class="hint-block">
          <div class="row-between wrap">
            <strong>{{activities[e.activity]||e.activity}}　{{e.author}}</strong>
            <span class="subtle">{{stamp(e.stamp)}}</span>
          </div>
          <p>{{e.message}}</p>
          <p v-if="e.attachment" class="subtle">证明文号　{{e.attachment}}</p>
        </div>
      </div>
    </AsyncState>
    <template v-if="r&&!r.closed" #actions>
      <button class="btn" @click="start('discuss')">回复或转办</button>
      <button class="btn-primary" @click="start('decide')">审结</button>
    </template>
  </Modal>
  <Modal v-if="action" :title="action==='decide'?'审结异议':'回复或转办'" :subtitle="id"
    :pending="working" :error="reason" @close="action=''" @submit="submit" submit="确认">
    <div class="form-grid">
      <label class="field" v-if="action==='decide'"><span>核减金额 · {{currency}}</span>
        <input v-model="reduction" type="number" :step="amountStep(currency)" min="0" required>
        <small>未核减时填零。核减额从应付余款中扣除。</small>
      </label>
      <label class="field" v-else><span>承办人</span><input v-model.trim="owner"></label>
      <label class="field"><span>{{action==='decide'?'入账日':'答复期限'}}</span><input v-model="day" type="date" required></label>
      <label class="field span-all"><span>证明文号</span><input v-model.trim="attachment"></label>
      <label class="field span-all"><span class="required">{{action==='decide'?'审结结论':'办理意见'}}</span>
        <textarea v-model.trim="message" rows="4" required></textarea>
      </label>
    </div>
  </Modal>
</template>
