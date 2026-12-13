<script setup lang="ts">
import { ref } from 'vue'
import { CalendarClock, Landmark, Plus, RotateCcw } from 'lucide-vue-next'
import { useList,useRead } from '@/core/lists'
import { doc,post } from '@/core/rpc'
import { type Profile,type AccountEntry,type PointAging,journalKinds } from '@/core/club'
import { storeQuery,storeForm } from '@/core/catalog'
import { shortDate,stamp,numeric,money,signedMoney } from '@/core/format'
import { payments } from '@/core/labels'
import { storeName,today } from '@/core/station'
import { notify } from '@/core/notices'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import AsyncState from '@/shared/AsyncState.vue'
import WalletSummary from './WalletSummary.vue'

const props=defineProps<{person:Profile;points:boolean}>()
const emit=defineEmits<{action:[mode:string];changed:[]}>()
const kind=ref('')
const horizon=ref(90)
const ledger=props.points?'points':'wallet'
const selected=ref<AccountEntry>()
const details=ref(false)
const summary=ref(false)
const kinds=props.points?
  ['opening','earn','adjust','spend','redeem','cancel-award','share','receive','expire','merge-credit','merge-debit']:
  ['opening','topup','withdraw','reversal','payment','refund','merge-credit','merge-debit']
const feed=useList<AccountEntry>(doc('members',props.person.id,ledger),()=>({
  ...storeQuery(),kind:kind.value,
}),{size:12})
const aging=useRead<PointAging>(doc('members',props.person.id,'expiry'),()=>({
  ...storeQuery(),days:horizon.value,
}),props.points)
function format(number:number,signed=false) {
  if (props.points) return (signed && number>0?'+':'')+numeric(number)
  return signed?signedMoney(number,props.person.currency):money(number,props.person.currency)
}
async function reverse(reason:string) {
  const wallet=doc('members',props.person.id,'wallet')
  await post(doc(wallet,selected.value!.id,'reverse'),{...storeForm(),reason})
  notify('已冲回充值',selected.value!.id)
  emit('changed')
}
</script>

<template>
  <div class="stack-wide">
    <div class="tools compact">
      <select v-model="kind" aria-label="变动类型">
        <option value="">全部变动</option>
        <option v-for="k in kinds" :key="k" :value="k">{{ journalKinds[k] }}</option>
      </select>
      <button v-if="points" class="btn" @click="details=true"><CalendarClock :size="16"/>到期明细</button>
      <button v-else class="btn" @click="summary=true"><Landmark :size="16"/>储值收支</button>
      <span class="grow"/>
      <template v-if="person.status==='active'">
        <template v-if="points">
          <button class="btn" @click="emit('action','redeem')">兑换礼品</button>
          <button class="btn-primary" @click="emit('action','adjust')">调整积分</button>
        </template>
        <template v-else>
          <button class="btn" @click="emit('action','cashout')">储值退款</button>
          <button class="btn-primary" @click="emit('action','topup')"><Plus :size="15"/>充值</button>
        </template>
      </template>
    </div>
    <div v-if="points && aging.data.value?.expiring" class="notch warn">
      至 {{ aging.data.value.until }} 将有 {{ numeric(aging.data.value.expiring) }} 积分到期。
    </div>
    <RecordSet :source="feed" compact v-slot="{items}" label="没有符合条件的变动记录">
      <table class="grid-table small">
        <thead>
          <tr><th>时间 / 门店</th><th>业务</th><th class="num">变动</th><th class="num">余额</th><th>关联单据</th><th>经办人</th><th v-if="!points">操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in items" :key="r.id">
            <td class="timestamp">{{ stamp(r.created_at) }}<span class="aux">{{ storeName(r.store_id) }}</span></td>
            <td class="memo">
              <span>{{ journalKinds[r.kind] || r.reason }}</span>
              <span class="aux" v-if="r.reason && r.reason!==journalKinds[r.kind]">{{ r.reason }}</span>
              <span class="aux" v-if="r.method && payments[r.method]">{{ payments[r.method] }}</span>
            </td>
            <td class="num weight" :class="r.delta>=0?'success':'warning'">{{ format(r.delta,true) }}</td>
            <td class="num">{{ format(r.balance) }}</td>
            <td><DocRef :code="r.ref"/><span v-if="r.expiry" class="aux">到期 {{ r.expiry }}</span></td>
            <td class="nowrap">{{ r.operator }}</td>
            <td class="fit" v-if="!points">
              <button
                v-if="r.kind==='topup' && shortDate(r.created_at)===today"
                class="btn-link" @click="selected=r"
              ><RotateCcw :size="13"/>撤销</button>
              <span v-else>—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </RecordSet>
  </div>
  <Modal v-if="details" title="积分到期明细" :subtitle="person.name" size="sm" @close="details=false">
    <div class="stack">
      <label class="field-inline">
        统计区间
        <select v-model="horizon">
          <option v-for="days in [7,30,60,90,180,365]" :key="days" :value="days">未来 {{ days }} 天</option>
        </select>
      </label>
      <AsyncState :loading="aging.loading.value" :error="aging.error.value" inline @retry="aging.refresh">
        <template v-if="aging.data.value">
          <p class="notch">{{ aging.data.value.until }} 前预计到期 {{ numeric(aging.data.value.expiring) }} 积分</p>
          <div class="row-between" v-for="r in aging.data.value.batches" :key="r.expiry">
            <span>{{ r.expiry || '长期' }}</span><b>{{ numeric(r.amount) }}</b>
          </div>
        </template>
      </AsyncState>
    </div>
  </Modal>
  <Ask
    v-if="selected" title="撤销当日充值" :subtitle="selected.id" submit="确认撤销" memo="撤销原因"
    :operation="reverse" danger @close="selected=undefined"
  >
    <p>本次将冲回 {{ money(selected.delta,person.currency,true) }}，原渠道为{{ payments[selected.method||''] }}。</p>
  </Ask>
  <WalletSummary v-if="summary" :person="person" @close="summary=false"/>
</template>
