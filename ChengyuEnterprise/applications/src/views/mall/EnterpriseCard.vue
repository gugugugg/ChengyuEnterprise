<script setup lang="ts">
import { ref } from 'vue'
import { PencilLine, Plus } from 'lucide-vue-next'
import { accounts, accountActions, chargeNames, period, progress, type Enterprise, type BankOrder, type History } from '@/core/mall'
import { current, issue, shortName } from '@/core/district'
import { money, stamp } from '@/core/format'
import { shopId, currency } from '@/core/station'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import MerchantForm from './MerchantForm.vue'
import BankDetails from './BankDetails.vue'

const props=defineProps<{id:string;asOf:string}>()
const emit=defineEmits<{close:[];changed:[];book:[id:string]}>()
const tab=ref('bank')
const action=ref('')
const selected=ref<BankOrder>()
const editing=ref(false)
const applying=ref(false)
const day=ref(props.asOf)
const jump=useJump()
const path='mall/tenants/'+props.id
const {data:r,refresh,error,loading}=useRead<Enterprise>(path,current(()=>({as_of:day.value})))
const account=useRead<{posting:{history:History[]}}>('mall/statement',
  current(()=>({tenant:props.id,as_of:day.value})),()=>tab.value==='posting')
const {perform,working,reason}=useAction()
function update(){
  applying.value=editing.value=false
  refresh()
  if(tab.value==='posting')account.refresh()
  emit('changed')
}
function review(row:BankOrder,key:string){
  selected.value=row
  action.value=key
}
function sign(memo:string){
  perform(async()=>{
    await issue('mall/accounts/'+selected.value!.id+'/review',{action:action.value,memo})
    notify(accountActions[action.value]+'完成',selected.value!.reference)
    selected.value=undefined
    update()
  },true)
}
</script>

<template>
  <Modal :title="r?.name||'联营商户'" :subtitle="id" size="xl" drawer @close="emit('close')">
    <AsyncState :loading="loading&&!r" :error="error" @retry="refresh">
      <div v-if="r" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="r.status" :terms="progress"/><strong>{{r.alias}}</strong>
            <span>{{r.category}}　·　{{r.registration}}　·　{{r.group_code}}</span>
          </div>
          <button class="btn" @click="editing=true"><PencilLine :size="15"/>变更资料</button>
        </div>
        <dl class="paper-band">
          <div><dt>联系人</dt><dd>{{r.contact}}</dd><small>{{r.phone}}</small></div>
          <div><dt>收款方式</dt><dd>{{accounts[r.collector]||r.collector}}</dd></div>
          <div><dt>起付 · {{r.base_currency}}</dt><dd>{{money(r.minimum,r.base_currency,true)}}</dd></div>
          <div><dt>{{r.combine?'同组结算':'独立结算'}}</dt><dd>{{r.hold?'暂缓付款':'正常结款'}}</dd></div>
        </dl>
        <p v-if="r.address">通讯地址　{{r.address}}</p>
        <nav class="tabs">
          <button :aria-pressed="tab==='bank'" @click="tab='bank'">收款指示</button>
          <button :aria-pressed="tab==='counter'" @click="tab='counter'">经营铺位 · {{r.counters.length}}</button>
          <button :aria-pressed="tab==='posting'" @click="tab='posting'">本店挂账</button>
        </nav>
        <div v-if="tab!=='counter'" class="row-between wrap">
          <label class="field-inline">核算日期 <input type="date" v-model="day"></label>
          <button v-if="tab==='bank'" class="btn" @click="applying=true"><Plus :size="15"/>申请收款指示</button>
        </div>
        <template v-if="tab==='bank'">
          <div class="hint-block">
            <strong>当日指示</strong>
            <span v-if="!Object.keys(r.terms.accounts).length">无适用指示</span>
            <span v-for="(v,k) in r.terms.accounts" :key="k">{{k}}　{{v}}　</span>
          </div>
          <div v-if="r.destinations.length" class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>渠道 / 账号</th><th>户名</th><th>有效期</th><th>申请 / 复核</th><th>进度</th><th>办理</th></tr></thead>
              <tbody><tr v-for="b in r.destinations" :key="b.id">
                <td>{{b.currency}} · {{accounts[b.channel]||b.channel}}<p class="mono">{{b.reference}}</p></td>
                <td>{{b.account_name}}<p class="subtle">{{b.bank}} {{b.branch}}</p></td>
                <td>{{period(b.valid_from,b.valid_to)}}<p class="subtle">{{b.comment}}</p></td>
                <td>{{b.applicant}} / {{b.signer||'未签'}}<p class="subtle">{{stamp(b.signed)}}</p></td>
                <td><StateTag :value="b.state" :terms="progress"/></td>
                <td>
                  <div v-if="b.state==='review'" class="row-tight">
                    <button class="btn-link" @click="review(b,'approve')">核准</button>
                    <button class="btn-link" @click="review(b,'return')">退回</button>
                  </div>
                  <button v-else-if="b.state==='valid'" class="btn-link" @click="review(b,'cancel')">注销</button>
                </td>
              </tr></tbody>
            </table>
          </div>
        </template>
        <div v-else-if="tab==='counter'" class="surface grid-wrap">
          <table class="grid-table">
            <thead><tr><th>门店 / 机台</th><th>柜名</th><th>约定经营期</th><th>合同</th><th>状态</th></tr></thead>
            <tbody><tr v-for="c in r.counters" :key="c.id">
              <td>{{shortName(c.store_id)}} / {{c.external_code}}</td>
              <td>
                <button v-if="c.store_id===shopId" class="btn-link" @click="jump.move('/hq/floor',{id:c.id})">{{c.trade_name}}</button>
                <span v-else>{{c.trade_name}}</span><p class="subtle">{{c.unit}}</p>
              </td>
              <td>{{period(c.starts,c.ends)}}</td><td>{{c.agreement||'—'}}</td>
              <td><StateTag :value="c.status" :terms="progress"/></td>
            </tr></tbody>
          </table>
          <p v-if="!r.counters.length" class="hint-block">尚未入场</p>
        </div>
        <AsyncState v-else :error="account.error.value" :loading="account.loading.value"
          :empty="!account.data.value?.posting.history.length" label="截至所选日期暂无挂账" @retry="account.refresh">
          <div class="surface grid-wrap"><table class="grid-table small">
            <thead><tr><th>凭据 / 发生日</th><th>柜组</th><th>款项</th><th>到期日</th>
              <th class="num">原额</th><th class="num">抵扣</th><th class="num">冻结</th><th class="num">余款</th></tr></thead>
            <tbody><tr v-for="p in account.data.value?.posting.history" :key="p.ref">
              <td><button class="stub-number" @click="jump.move('/hq/counter-pay',{order:p.ref,date:day})">{{p.ref}}</button>
                <p class="subtle">{{p.issued}}</p>
              </td>
              <td>{{p.counter}}</td><td>{{chargeNames[p.kind]||p.kind}}<p class="subtle">{{p.memo}}</p></td>
              <td>{{p.maturity}}</td>
              <td class="num">{{money(p.amount,currency)}}</td><td class="num">{{money(p.offset,currency)}}</td>
              <td class="num">{{money(p.frozen,currency)}}</td><td class="num">{{money(p.remaining,currency)}}</td>
            </tr></tbody>
          </table></div>
        </AsyncState>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="jump.move('/hq/daily',{tenant:id})">查日报</button>
      <button class="btn" @click="emit('book',id)">总账勾稽</button>
      <button class="btn-primary" @click="jump.move('/hq/counter-pay',{tenant:id,date:day})">商户结款</button>
    </template>
  </Modal>
  <MerchantForm v-if="editing&&r" :record="r" @close="editing=false" @saved="update"/>
  <BankDetails v-if="applying&&r" :record="r" @close="applying=false" @submitted="update"/>
  <OfficeNote v-if="selected" :title="accountActions[action]" :subtitle="selected.id" :danger="action!=='approve'"
    :pending="working" :error="reason" @save="sign" @close="selected=undefined">
    <h3>{{selected.account_name}}</h3>
    <p>{{selected.bank}} · {{selected.reference}} · {{selected.currency}}</p>
    <p>{{period(selected.valid_from,selected.valid_to)}}</p>
  </OfficeNote>
</template>
