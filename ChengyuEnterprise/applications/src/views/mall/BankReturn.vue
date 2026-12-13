<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { FileUp } from 'lucide-vue-next'
import { progress, replies, type Instruction, type Acknowledgement, type Response } from '@/core/bursar'
import { amountStep, fromMinor, money, toMinor } from '@/core/format'
import { currency, today } from '@/core/station'
import { issue } from '@/core/district'
import { upload } from '@/core/concourse'
import { notify, useAction } from '@/core/notices'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{record:Instruction}>()
const emit=defineEmits<{close:[];saved:[]}>()
const path='mall/instructions/'+props.record.id
const {perform,reason,working}=useAction()
const fileMode=ref(false)
const encoding=ref('gb18030')
const content=ref('')
const bankRef=ref('')
const memo=ref('')
const through=ref(today.value)
const instruction=ref((props.record.rows.find(r=>r.settled<r.amount)||props.record.rows[0]).id)
const receipt=ref('')
const row=computed(()=>props.record.rows.find(r=>r.id===instruction.value)!)
const date=ref(today.value)
const action=ref('paid')
const amount=ref('')
const fee=ref('')
const original=ref('')
const message=ref('')
const checked=ref<Acknowledgement[]>()
const payload=computed(()=>({
  through:through.value,bank_ref:bankRef.value,memo:memo.value,
  ...fileMode.value?{encoding:encoding.value,content:content.value}:{
    receipts:[{
      ref:instruction.value,receipt:receipt.value,day:date.value,action:action.value,
      amount:toMinor(amount.value,currency.value),fee:toMinor(fee.value,currency.value),
      original:original.value,reason:message.value,currency:currency.value,
    }],
  },
}))
watch([instruction,action],()=>{
  const entry=row.value
  const billing=action.value==='paid'
  amount.value=fromMinor(billing?entry.amount-entry.settled:action.value==='returned'?entry.settled:0,currency.value)
  fee.value=fromMinor(billing&&!entry.settled?entry.fee:0,currency.value)
  if(action.value!=='returned')original.value=''
},{immediate:true})
watch(payload,()=>checked.value=undefined)
function load(event:Event){
  const file=(event.target as HTMLInputElement).files?.[0]
  content.value=''
  if(file)perform(async()=>{
    content.value=await upload(file)
    bankRef.value=file.name
  },true)
}
function submit(){
  perform(async()=>{
    if(!checked.value){
      const preview=await issue<{rows:Acknowledgement[]}>(path+'/preview',payload.value)
      checked.value=preview.rows
      return
    }
    const result=await issue<Response>(path+'/reconcile',payload.value)
    notify('回盘 '+result.id+' 已登记',result.received+' 项，接收 '+(result.counts.accepted||0)+' 项，入账 '+result.posted.length+' 笔')
    emit('saved')
  },true)
}
</script>

<template>
  <Modal size="lg" title="登记回单" :subtitle="record.id" :pending="working" :error="reason"
    :submit="checked?'确认登记':'核对回单'" @submit="submit" @close="emit('close')">
    <div class="stack">
      <template v-if="!checked">
        <div class="segments">
          <button type="button" :aria-pressed="!fileMode" @click="fileMode=false">手工回单</button>
          <button type="button" :aria-pressed="fileMode" @click="fileMode=true"><FileUp :size="15"/>读回盘文件</button>
        </div>
        <div class="form-grid three">
          <label class="field"><span>核对截至</span><input type="date" v-model="through" required></label>
          <label class="field span-2"><span>银行交接号</span><input v-model.trim="bankRef"></label>
          <template v-if="fileMode">
            <label class="field"><span>字符编码</span>
              <select v-model="encoding"><option value="gb18030">GB18030</option><option value="utf-8-sig">UTF-8</option></select>
            </label>
            <label class="field span-2"><span>选择回盘文件</span>
              <input type="file" @change="load" :required="!content" accept=".bfr,.csv,.txt">
            </label>
          </template>
          <template v-else>
            <label class="field span-all"><span>付款行</span>
              <select v-model="instruction">
                <option v-for="r in record.rows" :key="r.id" :value="r.id">
                  {{r.seq}} · {{r.id}} · {{r.tenant}}　{{r.destination}} · {{money(r.amount,currency,true)}}
                </option>
              </select>
              <small>应付单 {{row.obligation}}　已到账 {{money(row.settled,currency,true)}}　预计手续费 {{money(row.fee,currency,true)}}</small>
            </label>
            <label class="field"><span>银行结果</span>
              <select v-model="action"><option v-for="(label,k) in replies" :key="k" :value="k">{{label}}</option></select>
            </label>
            <label class="field span-2"><span class="required">回单流水号</span><input required v-model.trim="receipt" autofocus></label>
            <label class="field"><span>银行日期</span><input required v-model="date" type="date"></label>
            <label class="field"><span>本次金额 · {{currency}}</span>
              <input type="number" v-model="amount" min="0" :step="amountStep(currency)" required>
            </label>
            <label class="field"><span>实际费用 · {{currency}}</span>
              <input type="number" v-model="fee" :step="amountStep(currency)" required>
            </label>
            <label v-if="action==='returned'" class="field span-all"><span class="required">原到账回单流水号</span>
              <input v-model.trim="original" required>
            </label>
            <label v-if="action!=='paid'" class="field span-all"><span>银行附言</span><input v-model.trim="message"></label>
          </template>
          <label class="field span-all"><span>交接备注</span><input v-model.trim="memo"></label>
        </div>
      </template>
      <template v-else>
        <div class="row-between wrap">
          <h3>截至 {{through}} · {{checked.length}} 项</h3>
          <button type="button" class="btn-link" @click="checked=undefined">返回修改</button>
        </div>
        <div class="surface grid-wrap">
          <table class="grid-table small">
            <thead><tr><th>银行日期</th><th>回单 / 付款行</th><th>结果</th><th class="num">金额</th><th class="num">费用</th><th>核对</th></tr></thead>
            <tbody><tr v-for="r in checked" :key="r.position">
              <td>{{r.payload.day}}</td><td>{{r.payload.receipt}}<p class="subtle">{{r.payload.ref}}</p></td>
              <td>{{replies[r.payload.action]||r.payload.action}}</td><td class="num">{{money(r.payload.amount,currency)}}</td>
              <td class="num">{{money(r.payload.fee,currency)}}</td>
              <td><StateTag :value="r.decision" :terms="progress"/><p class="subtle">{{r.reason}}</p></td>
            </tr></tbody>
          </table>
        </div>
        <p class="subtle">登记后保留整份回盘，按各行核对结果办理。</p>
      </template>
    </div>
  </Modal>
</template>
