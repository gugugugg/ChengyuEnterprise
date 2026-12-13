<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { fundKinds, type Statement, type Fund, type Accounts } from '@/core/bursar'
import { amountStep, money, shiftDays, toMinor } from '@/core/format'
import { currency, today } from '@/core/station'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import FundTerms from './FundTerms.vue'

const props=defineProps<{accounts?:Accounts;loading:boolean;error:string;asOf:string}>()
const emit=defineEmits<{changed:[]}>()
const list=computed(()=>props.accounts?.items||[])
const sums=computed(()=>props.accounts?.totals)
const selected=ref<Fund>()
const editing=ref(false)
const id=ref('')
const from=ref('')
const to=ref('')
const path=computed(()=>'mall/funds/'+id.value)
const log=useRead<Statement>(()=>path.value+'/statement',
  current(()=>({from:from.value,to:to.value})),()=>Boolean(id.value))
const {perform,reason,working}=useAction()
const transfer=ref<Fund>()
const origin=ref('')
const day=ref(today.value)
const memo=ref('')
const amount=ref('')
function edit(r?:Fund){
  selected.value=r
  editing.value=true
}
function display(r:Fund){
  from.value=shiftDays(props.asOf,-29)
  to.value=props.asOf
  id.value=r.id
}
function prepare(r:Fund){
  transfer.value=r
  origin.value=memo.value=amount.value=''
  day.value=today.value
}
function post(){
  perform(async()=>{
    const r=transfer.value!
    await issue('mall/funds/'+r.id+'/transfer',{
      date:day.value,from:origin.value||undefined,amount:toMinor(amount.value,currency.value),memo:memo.value,
    })
    notify('调拨登记完成',r.name+'　'+amount.value+' '+currency.value)
    transfer.value=undefined
    emit('changed')
  },true)
}
</script>

<template>
  <div class="tools">
    <span class="subtle">仅列在用专户，已授权付款计入在途预占。</span>
    <button class="btn" @click="edit()"><Plus :size="16"/>登记专户</button>
  </div>
  <AsyncState :error="error" :loading="loading" :empty="!list.length" label="尚未登记结款专户" @retry="emit('changed')">
    <dl v-if="sums" class="paper-band">
      <div><dt>余额 · {{currency}}</dt><dd>{{money(sums.balance,currency,true)}}</dd></div>
      <div><dt>留底</dt><dd>{{money(sums.protected,currency)}}</dd></div>
      <div><dt>在途预占</dt><dd>{{money(sums.reserved,currency)}}</dd></div>
      <div><dt>可支用</dt><dd>{{money(sums.available,currency,true)}}</dd></div>
    </dl>
    <div class="grid-wrap"><table class="grid-table">
      <thead><tr><th>专户</th><th>开户行</th><th class="num">账面</th><th class="num">留底</th><th class="num">在途</th>
        <th class="num">其中费用</th><th class="num">预占笔数</th><th class="num">可支用</th><th>办理</th></tr></thead>
      <tbody><tr v-for="r in list" :key="r.id">
        <td><button class="btn-link" @click="display(r)">{{r.name}}</button><p class="subtle mono">{{r.id}}</p></td>
        <td>{{r.bank}}<p class="subtle">{{r.source}}</p></td>
        <td class="num">{{money(r.balance,currency)}}</td><td class="num">{{money(r.protected,currency)}}</td>
        <td class="num">{{money(r.reserved,currency)}}</td><td class="num">{{money(r.charges,currency)}}</td>
        <td class="num">{{r.slips}}</td><td class="num">{{money(r.available,currency)}}</td>
        <td><div class="row-tight">
          <button class="btn-link" @click="display(r)">流水</button>
          <button class="btn-link" @click="prepare(r)">调入</button>
          <button class="btn-link" @click="edit(r)">约定</button>
        </div></td>
      </tr></tbody>
    </table></div>
  </AsyncState>
  <FundTerms v-if="editing" :fund="selected" @close="editing=false" @saved="editing=false;emit('changed')"/>
  <Modal v-if="transfer" title="调入资金" :subtitle="transfer.name+' · '+transfer.id" :pending="working" :error="reason"
    submit="登记调入" @submit="post" @close="transfer=undefined">
    <div class="form-grid">
      <label class="field span-all"><span>调出专户</span>
        <select v-model="origin"><option value="">外部拨入</option>
          <option v-for="r in list.filter(a=>a.id!==transfer?.id)" :key="r.id" :value="r.id">
            {{r.name}}　可支用 {{money(r.available,currency,true)}}
          </option>
        </select>
      </label>
      <label class="field"><span>入账日</span><input type="date" v-model="day" required></label>
      <label class="field"><span>金额 · {{currency}}</span>
        <input type="number" v-model="amount" :min="amountStep(currency)" :step="amountStep(currency)" required>
      </label>
      <label class="field span-all"><span class="required">用途与凭据</span><textarea rows="2" v-model.trim="memo" required/></label>
    </div>
  </Modal>
  <Modal v-if="id" title="专户流水" :subtitle="id" size="xl" drawer @close="id=''">
    <div class="stack">
      <div class="row-tight wrap">
        <label class="field-inline">自 <input type="date" v-model="from"></label>
        <label class="field-inline">至 <input type="date" v-model="to" :min="from"></label>
      </div>
      <AsyncState :loading="log.loading.value" :error="log.error.value" @retry="log.refresh">
        <template v-if="log.data.value">
          <dl class="paper-band">
            <div><dt>期初</dt><dd>{{money(log.data.value.opening,currency)}}</dd></div>
            <div><dt>收入</dt><dd>{{money(log.data.value.debit,currency)}}</dd></div>
            <div><dt>支出</dt><dd>{{money(log.data.value.credit,currency)}}</dd></div>
            <div><dt>期末</dt><dd>{{money(log.data.value.closing,currency)}}</dd></div>
          </dl>
          <div class="surface grid-wrap"><table class="grid-table small">
            <thead><tr><th>日期</th><th>单据号</th><th>用途</th><th class="num">收入</th><th class="num">支出</th>
              <th class="num">余额</th><th>经办人</th></tr></thead>
            <tbody><tr v-for="r in log.data.value.rows" :key="r.id">
              <td>{{r.business_date}}</td><td class="mono">{{r.doc}}</td>
              <td>{{fundKinds[r.kind]||r.kind}}<p class="subtle">{{r.memo}}</p></td>
              <td class="num">{{money(r.debit,currency)}}</td><td class="num">{{money(r.credit,currency)}}</td>
              <td class="num">{{money(r.balance,currency)}}</td><td>{{r.operator}}</td>
            </tr></tbody>
          </table></div>
          <p v-if="!log.data.value.rows.length" class="subtle">期内没有资金进出</p>
        </template>
      </AsyncState>
    </div>
  </Modal>
</template>
