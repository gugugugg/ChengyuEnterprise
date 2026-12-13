<script setup lang="ts">
import { computed,ref } from 'vue'
import { doc,post } from '@/core/rpc'
import { command } from '@/core/commerce'
import { type Glossary } from '@/core/labels'
import { type Carton } from '@/core/delivery'
import { useList,useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { storeCurrency,operator,today } from '@/core/station'
import { amountStep,toMinor,stamp,money,shiftDays } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import DocRef from '@/shared/DocRef.vue'

interface Issue {
  id:string
  store_id:string
  round_id:string
  order_id:string
  note:string
  reason:string
  reported:string
  opened_by:string
  status:string
  owner:string|null
  action:string|null
  conclusion:string|null
  responsibility:string|null
  settlement:number|null
  promised_on:string|null
  follow_up:string|null
}
interface Detail extends Issue {
  crates:Carton[]
  history:{seq:number;actor:string;memo:string;recorded:string}[]
}
const props=defineProps<{store:string}>()
const emit=defineEmits<{trip:[id:string];changed:[]}>()
const unit=storeCurrency(props.store)
const states:Glossary={open:['待处置','orange'],working:['跟进中','blue'],closed:['已结案','green']}
const outcomes:Record<string,string>={redeliver:'改约重送',collect:'转到店领取',claim:'承运赔付',service:'转至售后'}
const labels:Record<string,string>={assign:'分派协调人',contact:'登记沟通',intake:'确认回站验收'}
const state=ref('')
const user=ref('')
const oid=ref('')
const selected=ref('')
const action=ref('')
const report=ref('redeliver')
const promised=ref(shiftDays(today.value,1))
const opens=ref('09:00')
const shuts=ref('18:00')
const cause=ref('门店')
const payment=ref<number|string>('')
const linked=ref('')
const decision=ref('')
const boxes=ref<string[]>([])
const {perform,working,reason}=useAction()
const feed=useList<Issue>('delivery/incidents',()=>({
  store_id:props.store,status:state.value,owner:user.value,order_id:oid.value,
}))
const {data:r,error,loading,refresh}=useRead<Detail>(()=>doc('delivery/incidents',selected.value),{store_id:props.store},()=>!!selected.value)
const returns=computed(()=>r.value?.crates.filter(b=>b.load_state==='return')||[])
function openReport(item:Issue) {
  selected.value=item.id
  boxes.value=[]
  cause.value='门店'
  payment.value=linked.value=decision.value=''
}
async function save(params:object) {
  r.value=await post<Detail>(doc('delivery/incidents',selected.value,action.value),{...command(props.store),...params})
  notify('配送异常已更新',selected.value)
  emit('changed')
  feed.refresh()
  boxes.value=[]
  action.value=''
}
function record(note:string) {
  return save({owner:note,message:note,boxes:boxes.value})
}
function complete() {
  perform(()=>save({
    action:report.value,conclusion:decision.value,settlement:toMinor(payment.value,unit),
    responsibility:cause.value,reference:linked.value,
    ...(report.value==='redeliver'&&{promised:promised.value,opens:opens.value,shuts:shuts.value}),
  }),true)
}
</script>

<template>
  <section class="surface">
    <div class="tools">
      <select aria-label="处理状态" v-model="state">
        <option value="">全部状态</option><option v-for="(term,key) in states" :key :value="key">{{ term[0] }}</option>
      </select>
      <input v-model.trim="user" placeholder="协调人"><input v-model.trim="oid" placeholder="订单编号">
    </div>
    <RecordSet :source="feed" v-slot="{items}" scroll label="暂未登记配送异常">
      <table class="grid-table">
        <thead><tr><th>协调单</th><th>车班 / 配送单</th><th>登记人</th><th>原因</th>
          <th>协调人</th><th>状态</th><th class="stick">操作</th></tr></thead>
        <tbody><tr v-for="item in items" :key="item.id" class="clickable" @click="openReport(item)">
          <td><DocRef :code="item.id"/><span class="aux">{{ stamp(item.reported) }}</span></td>
          <td @click.stop><DocRef :code="item.round_id" link @open="$emit('trip',item.round_id)"/><span class="aux">{{ item.note }}</span></td>
          <td>{{ item.opened_by }}</td><td>{{ item.reason }}</td><td>{{ item.owner||'—' }}</td>
          <td><StateTag :value="item.status" :terms="states"/></td>
          <td class="stick fit"><button class="btn-link">{{ item.status==='closed'?'查看':'协调' }}</button></td>
        </tr></tbody>
      </table>
    </RecordSet>
  </section>
  <Modal v-if="selected" title="配送协调单" :subtitle="selected" size="lg" @close="selected=''">
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <StateTag :value="r.status" :terms="states"/><DocRef :code="r.order_id"/>
          <span>协调人 {{ r.owner||'待分派' }}</span>
        </div>
        <p class="notch warn">{{ r.reason }}</p>
        <h3>未交付周转箱</h3>
        <label class="row-between" v-for="b in r.crates" :key="b.id">
          <span class="row-tight">
            <input type="checkbox" v-if="b.load_state==='return'" v-model="boxes" :value="b.id">
            {{ b.id }}　{{ b.class }}
          </span>
          <span>{{ b.load_state==='return'?'待收回':'已交回' }}</span>
        </label>
        <dl v-if="r.action" class="detail-grid">
          <div><dt>处理方式</dt><dd>{{ outcomes[r.action] }}</dd></div>
          <div><dt>责任方</dt><dd>{{ r.responsibility }}</dd></div>
          <div><dt>跟进单号</dt><dd>{{ r.follow_up||'—' }}</dd></div>
          <div><dt>结算金额</dt><dd>{{ money(r.settlement,unit,true) }}</dd></div>
        </dl>
        <ol class="timeline">
          <li v-for="event in r.history" :key="event.seq">
            <strong>{{ event.actor }}</strong>　<span class="gloss">{{ stamp(event.recorded) }}</span>
            <p>{{ event.memo }}</p>
          </li>
        </ol>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r&&r.status!=='closed'">
        <button class="btn-link" @click="action='assign'">分派</button>
        <button class="btn-link" @click="action='contact'">登记沟通</button><span class="grow"/>
        <button v-if="returns.length" class="btn-primary" :disabled="!boxes.length" @click="action='intake'">回站验收 · {{ boxes.length }}</button>
        <button class="btn-primary" v-else @click="action='resolve';reason=''">处理结案</button>
      </template>
      <button class="btn" v-else @click="selected=''">关闭</button>
    </template>
  </Modal>
  <Ask v-if="labels[action]" :title="labels[action]" :submit="labels[action]" :operation="record" :value="action==='assign'?operator:''"
    :memo="action==='intake'?undefined:action==='assign'?'协调人':'沟通记录'" @close="action=''">
    <p v-if="action==='intake'">已回站的周转箱　{{ boxes.join('、') }}</p>
  </Ask>
  <Modal v-if="action==='resolve'" title="处理结案" :subtitle="selected" submit="确认结案" :pending="working" :error="reason"
    @close="action=''" @submit="complete">
    <div class="form-grid">
      <label class="field">处理方式
        <select v-model="report"><option v-for="(label,key) in outcomes" :key :value="key">{{ label }}</option></select>
      </label>
      <label class="field">责任方<input v-model.trim="cause" required></label>
      <template v-if="report==='redeliver'">
        <label class="field span-all">改约日<input type="date" v-model="promised" required></label>
        <label class="field">开始时间<input type="time" v-model="opens" required></label>
        <label class="field">结束时间<input type="time" v-model="shuts" required></label>
      </template>
      <label class="field" v-else>后续单号<input v-model.trim="linked"></label>
      <label class="field">结算金额<input type="number" v-model="payment" :step="amountStep(unit)" placeholder="0"></label>
      <label class="field span-all">处理结论<textarea rows="2" v-model.trim="decision" required/></label>
    </div>
  </Modal>
</template>
