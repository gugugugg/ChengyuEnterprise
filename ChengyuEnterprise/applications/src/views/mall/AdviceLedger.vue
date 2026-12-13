<script setup lang="ts">
import { ref } from 'vue'
import { current, issue } from '@/core/district'
import { progress, replies, type Audit, type Response, type Acknowledgement } from '@/core/bursar'
import { saveCopy } from '@/core/concourse'
import { currency, today } from '@/core/station'
import { money, stamp, signedMoney } from '@/core/format'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{path:string}>()
const emit=defineEmits<{book:[id:string];changed:[]}>()
const through=ref(today.value)
const id=ref('')
const {data:a,error,loading,refresh}=useRead<Audit>(props.path+'/audit',current(()=>({through:through.value})))
const packet=useRead<{id:string;arrived:string;notes:string;rows:(Acknowledgement&{transfer?:string;response?:string})[];counts:Record<string,number>}>(
  ()=>'mall/receipt-batches/'+id.value,current(),()=>Boolean(id.value))
const {perform,working,reason}=useAction()
function collect(){
  perform(async()=>{
    await saveCopy('mall/receipt-batches/'+id.value)
    notify('已取回盘留底',id.value)
  },true)
}
function confirm(){
  perform(async()=>{
    const next=await issue<Response>('mall/receipt-batches/'+id.value+'/reopen',{through:through.value})
    notify('未到期件已重核',next.id+' · 登记 '+next.received+' 项')
    id.value=''
    emit('changed')
  },true)
}
</script>

<template>
  <div class="stack">
    <label class="field-inline">核对截至 <input type="date" v-model="through"></label>
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <template v-if="a">
        <div class="surface grid-wrap">
          <table class="grid-table small">
            <thead><tr><th>交接批号</th><th class="num">原额</th><th class="num">到账</th><th class="num">退汇</th>
              <th class="num">待收</th><th class="num">重办</th><th class="num">费用</th>
              <th class="num">费用差</th><th class="num">实扣</th></tr></thead>
            <tbody><tr v-for="b in a.batches" :key="b.batch">
              <td>{{b.batch}}<p class="subtle">{{b.account}}</p></td><td class="num">{{money(b.amount,currency)}}</td>
              <td class="num">{{money(b.paid,currency)}}</td><td class="num">{{money(b.returned,currency)}}</td>
              <td class="num">{{money(b.awaiting,currency)}}</td><td class="num">{{money(b.replacement,currency)}}</td>
              <td class="num">{{money(b.fee,currency)}}</td><td class="num">{{signedMoney(b.variation,currency)}}</td>
              <td class="num">{{money(b.debit,currency)}}</td>
            </tr></tbody>
          </table>
        </div>
        <h3>逐笔核销</h3>
        <div class="surface grid-wrap">
          <table class="grid-table small">
            <thead><tr><th>付款行 / 应付单</th><th>商户</th><th class="num">净付</th><th class="num">待收</th>
              <th class="num">重办</th><th>最近回单</th><th>结果</th></tr></thead>
            <tbody><tr v-for="r in a.details" :key="r.ref">
              <td>{{r.ref}}<p><button class="stub-number" @click="emit('book',r.order)">{{r.order}}</button></p></td>
              <td>{{r.seller}}</td><td class="num">{{money(r.net,currency)}}</td>
              <td class="num">{{money(r.awaiting,currency)}}</td><td class="num">{{money(r.replacement,currency)}}</td>
              <td>{{r.last||'—'}}</td><td><StateTag :terms="progress" :value="r.state"/></td>
            </tr></tbody>
          </table>
        </div>
        <template v-if="a.accepted.length">
          <h3>回单记录</h3>
          <div class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>银行日期</th><th>回单流水号</th><th>结果</th><th>付款行</th>
                <th class="num">金额</th><th class="num">费用</th><th class="num">累计净付</th></tr></thead>
              <tbody><tr v-for="(r,i) in a.accepted" :key="i">
                <td>{{r.day}}</td><td>{{r.applied||r.receipt}}</td><td>{{replies[r.action]||r.action}}</td>
                <td>{{r.ref}}</td><td class="num">{{money(r.amount,currency)}}</td>
                <td class="num">{{money(r.fee,currency)}}</td><td class="num">{{money(r.net,currency)}}</td>
              </tr></tbody>
            </table>
          </div>
        </template>
        <h3>回盘簿 · {{a.logs.length}}</h3>
        <div v-if="a.logs.length" class="surface grid-wrap">
          <table class="grid-table small">
            <thead><tr><th>回盘号 / 到件时间</th><th>银行交接号</th><th>经办人</th><th class="num">收到</th>
              <th class="num">接收</th><th class="num">重复</th><th class="num">待到期</th><th class="num">差错</th></tr></thead>
            <tbody><tr v-for="r in a.logs" :key="r.id">
              <td><button class="stub-number" @click="id=r.id">{{r.id}}</button><p class="subtle">{{stamp(r.arrived)}}</p></td>
              <td>{{r.bank_ref||'—'}}</td><td>{{r.operator}}</td><td class="num">{{r.received}}</td>
              <td class="num">{{r.accepted}}</td><td class="num">{{r.duplicates}}</td>
              <td class="num">{{r.waiting}}</td><td class="num">{{r.errors}}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
    </AsyncState>
    <Modal v-if="id" :title="'回盘 '+id" :subtitle="stamp(packet.data.value?.arrived)" size="lg" :pending="working"
      :error="reason" @close="id=''">
      <AsyncState :loading="packet.loading.value" :error="packet.error.value" @retry="packet.refresh">
        <div v-if="packet.data.value" class="stack">
          <p v-if="packet.data.value.notes">{{packet.data.value.notes}}</p>
          <div class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>序</th><th>回单</th><th>日期</th><th>结果</th><th class="num">金额</th><th>核对</th><th>记账</th></tr></thead>
              <tbody><tr v-for="r in packet.data.value.rows" :key="r.position">
                <td>{{r.position}}</td><td>{{r.payload.receipt}}</td><td>{{r.payload.day}}</td>
                <td>{{replies[r.payload.action]||r.payload.action}}</td><td class="num">{{money(r.payload.amount,currency)}}</td>
                <td><StateTag :value="r.decision" :terms="progress"/><p class="subtle">{{r.response}}</p></td>
                <td>{{r.transfer||'—'}}</td>
              </tr></tbody>
            </table>
          </div>
        </div>
      </AsyncState>
      <template #actions>
        <button class="btn" @click="collect">取回盘留底</button>
        <button v-if="packet.data.value?.counts.waiting" class="btn-primary" @click="confirm">重核待到期件</button>
      </template>
    </Modal>
  </div>
</template>
