<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { doc,get,post } from '@/core/rpc'
import { type Receipt,type ServiceDetail,claims,encounter } from '@/core/trade'
import { selections,toItems } from '@/core/returns'
import { storeForm,storeQuery } from '@/core/catalog'
import { useAction,notify } from '@/core/notices'
import { shop,operator } from '@/core/station'
import { money,stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import ReturnLines from './ReturnLines.vue'

const props=defineProps<{receipt?:Receipt}>()
const emit=defineEmits<{close:[];saved:[id:string]}>()
const ticket=shallowRef(props.receipt)
const key=ref('')
const kind=ref(props.receipt?'return':'complaint')
const assigned=ref('')
const contact=ref('')
const person=ref('')
const source=ref('counter')
const message=ref('')
const rows=ref(ticket.value?selections(ticket.value):[])
const {perform,working,reason}=useAction()
function link() {
  if (!key.value.trim()) return
  perform(async()=>{
    const found=await get<Receipt>(doc('orders',key.value.trim()),storeQuery())
    ticket.value=found
    rows.value=selections(found)
  },true)
}
function save() {
  perform(async()=>{
    const result=await post<ServiceDetail>('cases',{
      ...storeForm(),kind:kind.value,customer:person.value||'到店顾客',contact:contact.value,source:source.value,
      order_id:ticket.value?.id,assigned:assigned.value||undefined,reason:message.value.trim(),
      lines:ticket.value?toItems(rows.value):[],
    })
    notify('售后工单已登记',result.id)
    emit('saved',result.id)
  },true)
}
</script>

<template>
  <Modal title="售后登记" :subtitle="shop.name" size="lg" submit="登记工单" :pending="working" :error="reason"
    :disabled="!message.trim()||(!ticket&&!!key.trim())" @close="emit('close')" @submit="save">
    <div class="stack-wide">
      <div class="form-grid">
        <label class="field">服务类型<select v-model="kind">
          <option v-for="(v,k) in claims" :key="k" :value="k">{{ v }}</option>
        </select></label>
        <label class="field">受理渠道<select v-model="source">
          <option v-for="(v,k) in encounter" :key="k" :value="k">{{ v }}</option>
        </select></label>
        <label class="field">顾客称呼<input v-model.trim="person" placeholder="到店顾客"></label>
        <label class="field">联系方式<input v-model.trim="contact" placeholder="电话或邮箱"></label>
      </div>
      <div class="stack" v-if="ticket">
        <div class="row-between wrap">
          <strong>{{ ticket.id }}</strong>
          <p class="gloss">{{ stamp(ticket.created_at) }}　实收 {{ money(ticket.net,ticket.currency,true) }}</p>
          <button v-if="!receipt" type="button" class="btn-link" @click="ticket=undefined;key=''">解除关联</button>
        </div>
        <ReturnLines v-model="rows" :unit="ticket.currency" service/>
        <p class="gloss">可勾选涉及商品以便后续退款。登记工单不会变更原单。</p>
      </div>
      <div v-else class="field">
        <span :class="{required:['return','exchange'].includes(kind)}">关联小票</span>
        <div class="unit-input">
          <input v-model.trim="key" placeholder="扫描或输入原小票号" @keydown.enter.prevent="link" :required="['return','exchange'].includes(kind)">
          <button type="button" class="btn" :disabled="!key" @click="link">加载原单</button>
        </div>
      </div>
      <label class="field"><span class="required">问题与诉求</span><textarea v-model="message" required rows="3" placeholder="记录现场情况和顾客希望的处理方式"/></label>
      <div class="field">
        <span>拟交办人</span>
        <div class="unit-input"><input v-model.trim="assigned" placeholder="可由服务台稍后分派">
          <button type="button" class="btn" @click="assigned=operator">本人</button>
        </div>
      </div>
    </div>
  </Modal>
</template>
