<script setup lang="ts">
import { ref,computed,shallowRef } from 'vue'
import { doc,get,post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { storeForm,storeQuery } from '@/core/catalog'
import { type Receipt,type ServiceDetail,serviceState,caseActions,encounter } from '@/core/trade'
import { storeCurrency,storeName,operator,refreshStatus } from '@/core/station'
import { money,qty,stamp } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import ReturnForm from './ReturnForm.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];sale:[id:string];refund:[id:string]}>()
const {data:r,loading,error,refresh}=useRead<ServiceDetail>(doc('cases',props.id),storeQuery)
const active=computed(()=>['open','assigned','waiting'].includes(r.value?.status||''))
const title:Record<string,string>={assign:'分派工单',resolve:'记录处理结果',close:'回访办结',contact:'联系顾客',reopen:'重新受理'}
const captions:Record<string,string>={assign:'处理人',resolve:'解决方案',close:'回访反馈',contact:'联系记录',reopen:'重新受理原因'}
const names:Record<string,string>={assign:'assigned',resolve:'resolution',close:'feedback',contact:'message',reopen:'reason'}
const action=ref('')
const message=ref('')
const waiting=ref(false)
const receipt=shallowRef<Receipt>()
const {perform,working,reason}=useAction()
function open(key:string) {
  message.value=key==='assign'?(r.value?.assigned||operator.value):''
  reason.value=''
  waiting.value=false
  action.value=key
}
function submit() {
  perform(async()=>{
    const key=action.value
    r.value=await post<ServiceDetail>(doc('cases',props.id,key),{
      ...storeForm(),[names[key]]:message.value.trim(),wait_for_customer:waiting.value,
    })
    action.value=''
    emit('changed')
    notify(title[key]+'成功',props.id)
  },true)
}
function start() {
  perform(async()=>{
    receipt.value=await get<Receipt>(doc('orders',r.value!.order_id!),storeQuery())
  },true)
}
function updated() {
  emit('changed')
  refreshStatus().catch(()=>{})
}
</script>

<template>
  <Modal title="售后工单" :subtitle="id" size="lg" drawer :error="!action?reason:''" @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="r" class="stack-wide">
        <div class="row-between wrap">
          <div class="row-tight">
            <h2>{{ r.category }}</h2>
            <StateTag :value="r.status" :terms="serviceState"/>
            <span class="tag red" v-if="r.overdue">已超期</span>
          </div>
          <DocRef :code="id" label="工单编号"/>
        </div>
        <dl class="detail-grid three">
          <div><dt>顾客</dt><dd>{{ r.customer }}</dd></div>
          <div><dt>联系方式</dt><dd>{{ r.contact||'—' }}</dd></div>
          <div><dt>受理渠道</dt><dd>{{ encounter[r.source] }}</dd></div>
          <div><dt>受理门店</dt><dd>{{ storeName(r.store_id) }}</dd></div>
          <div><dt>处理人</dt><dd>{{ r.assigned||'未分派' }}</dd></div>
          <div><dt>办理时限</dt><dd>{{ stamp(r.due_at) }}</dd></div>
          <div v-if="r.order_id"><dt>原小票</dt><dd><DocRef :code="r.order_id" link @open="emit('sale',r.order_id!)"/></dd></div>
          <div v-if="r.refund_id"><dt>退款单</dt><dd><DocRef :code="r.refund_id" link @open="emit('refund',r.refund_id!)"/></dd></div>
          <div v-if="r.replacement_id"><dt>换出小票</dt><dd><DocRef :code="r.replacement_id" link @open="emit('sale',r.replacement_id!)"/></dd></div>
          <div class="span-all"><dt>问题与诉求</dt><dd>{{ r.reason }}</dd></div>
          <div class="span-all" v-if="r.resolution"><dt>处理结果</dt><dd>{{ r.resolution }}</dd></div>
        </dl>
        <div class="grid-wrap line" v-if="r.lines.length">
          <table class="grid-table">
            <thead><tr><th>涉及商品</th><th>原行号</th><th class="num">数量</th><th class="num">登记金额</th></tr></thead>
            <tbody><tr v-for="s in r.lines" :key="s.position">
              <td>{{ s.name }}<span class="aux mono">{{ s.sku }}</span></td><td>{{ s.original_position }}</td>
              <td class="num">{{ qty(s.qty_milli) }} {{ s.unit }}</td><td class="num">{{ money(s.requested,storeCurrency(r.store_id),true) }}</td>
            </tr></tbody>
          </table>
        </div>
        <h3>处理进展</h3>
        <div class="timeline">
          <article v-for="event in r.events" :key="event.id">
            <div class="row-between wrap">
              <strong>{{ caseActions[event.action]||event.action }} · {{ event.operator }}</strong>
              <span class="gloss">{{ stamp(event.created_at) }}</span>
            </div>
            <p>{{ event.message }}</p>
          </article>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <button class="btn" v-if="!active" @click="open('reopen')">重新受理</button>
        <button class="btn" v-if="active" @click="open('assign')">分派工单</button>
        <button class="btn" v-if="r.status!=='closed'" @click="open('contact')">联系顾客</button>
        <span class="grow"/>
        <button class="btn" v-if="active&&r.order_id&&r.lines.length&&!r.refund_id" @click="start">{{ r.kind==='exchange'?'办理换货':'办理退款' }}</button>
        <button class="btn-primary" v-if="active" @click="open('resolve')">记录处理结果</button>
        <button class="btn-primary" v-if="r.status==='resolved'" @click="open('close')">回访办结</button>
        <button class="btn" v-if="r.status==='closed'" @click="emit('close')">关闭</button>
      </template>
    </template>
  </Modal>
  <Modal v-if="action" :title="title[action]" :subtitle="id" submit="保存" :pending="working" :error="reason" :disabled="!message.trim()"
    @submit="submit" @close="open('')">
    <div class="stack">
      <label class="field">
        <span class="required">{{ captions[action] }}</span>
        <input v-if="action==='assign'" v-model.trim="message" required autofocus>
        <textarea v-else v-model="message" rows="3" required autofocus/>
      </label>
      <label class="option" v-if="action==='contact'"><input v-model="waiting" type="checkbox">等待顾客回复</label>
    </div>
  </Modal>
  <ReturnForm v-if="receipt" :receipt="receipt" :service="r" @close="receipt=undefined"
    @refund="updated();emit('refund',$event)" @exchange="updated();emit('sale',$event)"/>
</template>
