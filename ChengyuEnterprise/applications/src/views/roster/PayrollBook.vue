<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { useAction, notify } from '@/core/notices'
import { currency, today } from '@/core/station'
import { money, toMinor, timeOf, amountStep, stamp } from '@/core/format'
import { payrollStates, downloadList, type Wage } from '@/core/roster'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import WageRows from './WageRows.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];change:[];view:[string]}>()
const jump=useJump()
const path='roster/pay/'+props.id
const {data:doc,loading,error,refresh}=useRead<Wage>(path,current())
const {reason,working,perform}=useAction()
const who=ref('')
const selected=computed(()=>doc.value?.rows.find(r=>r.staff===who.value)||doc.value?.rows[0])
const day=ref(today.value)
const memo=ref('')
const amount=ref('')
const modal=ref('')
const names:Record<string,string>={
  confirm:'签批费用',cancel:'作废费用单',refresh:'按工时重算',post:'转入财务',adjust:'费用调整',
}
function ask(action:string){
  amount.value=''
  memo.value=''
  reason.value=''
  modal.value=action
}
function run(){
  perform(async()=>{
    const action=modal.value
    const values=action==='adjust'?{
      amount:toMinor(amount.value,currency.value),staff:selected.value?.staff,reason:memo.value,
    }:action==='post'?{day:day.value}:{}
    doc.value=await issue<Wage>(path+'/'+action,values)
    notify('已办理'+names[action],doc.value.expense||props.id)
    emit('change')
    modal.value=''
  },true)
}
</script>

<template>
  <Modal :title="doc?.title||'人事费用单'" :subtitle="id" size="xl" @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="doc" class="stack">
        <div class="actions">
          <StateTag :terms="payrollStates" :value="doc.state"/>
          <span>{{doc.starts}} 至 {{doc.ends}}　制单 {{doc.creator}}</span>
          <span v-if="doc.approver">签批 {{doc.approver}}</span>
          <span class="grow"/>
          <span>{{doc.headcount}} 人</span><h3>{{money(doc.amount,currency,true)}}</h3>
        </div>
        <WageRows detail :items="doc.rows" :selected="selected?.staff" @pick="who=$event"/>
        <template v-if="selected">
          <div class="row-tight">
            <h3>{{selected.name}} · 计薪明细</h3>
            <span class="grow"/>
            <button class="btn-link" v-if="doc.state==='draft'" @click="ask('adjust')">调整该员工费用</button>
          </div>
          <div class="grid-wrap surface">
            <table class="grid-table small">
              <thead><tr><th>工时单</th><th>日期</th><th>班型</th><th>时段</th><th>计薪分钟</th>
                <th class="num">时薪</th><th class="num">金额</th></tr></thead>
              <tbody><tr v-for="r in selected.details" :key="r.card">
                <td><button class="btn-link" @click="emit('view',r.card)">{{r.card}}</button></td>
                <td>{{r.date}}</td><td>{{r.duty}}</td><td>{{timeOf(r.starts)}} – {{timeOf(r.ends)}}</td>
                <td>{{r.minutes}}</td><td class="num">{{money(r.hourly,currency)}}</td>
                <td class="num">{{money(r.total,currency)}}</td>
              </tr></tbody>
            </table>
          </div>
          <p v-for="r in doc.changes.filter(c=>c.staff===selected?.staff)" :key="r.id" class="subtle">
            {{stamp(r.created)}}　{{r.clerk}}　{{r.reason}}　{{money(r.amount,currency,true)}}
          </p>
        </template>
        <p v-if="doc.expense">已在 {{stamp(doc.posted)}} 入账　
          <button class="btn-link" @click="jump.move('/hq/vouchers',{id:doc.expense})">{{doc.expense}}</button>
        </p>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="doc">
        <button class="btn" @click="downloadList(path+'/file')">下载费用清单</button>
        <button class="btn-link" v-if="['draft','signed'].includes(doc.state)" @click="ask('cancel')">作废</button>
        <span class="grow"/>
        <button class="btn" @click="emit('close')">关闭费用单</button>
        <template v-if="doc.state==='draft'">
          <button class="btn" @click="ask('refresh')">按工时重算</button>
          <button class="btn-primary" @click="ask('confirm')">签批费用</button>
        </template>
        <button class="btn-primary" v-if="doc.state==='signed'" @click="ask('post')">转入财务</button>
      </template>
    </template>
  </Modal>
  <Modal v-if="modal&&doc" :title="names[modal]" :subtitle="id" submit="确认办理" :pending="working" :error="reason"
    :danger="modal==='cancel'" @close="modal=''" @submit="run">
    <div class="stack" v-if="modal==='adjust'">
      <h3>{{selected?.staff}} · {{selected?.name}}</h3>
      <label class="field"><span>增减金额 · {{currency}}</span>
        <input type="number" v-model="amount" :step="amountStep(currency)" required placeholder="扣款填负数" autofocus>
      </label>
      <label class="field"><span>调整原因</span><input v-model.trim="memo" required></label>
    </div>
    <div class="stack" v-else>
      <p>{{doc.title}}　{{doc.headcount}} 人　金额 {{money(doc.amount,currency,true)}}</p>
      <label v-if="modal==='post'" class="field"><span>记账日</span><input type="date" required v-model="day"></label>
    </div>
  </Modal>
</template>
