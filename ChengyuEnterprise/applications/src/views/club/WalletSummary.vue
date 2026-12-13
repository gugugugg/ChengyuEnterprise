<script setup lang="ts">
import { computed,onMounted,ref,shallowRef } from 'vue'
import { Download } from 'lucide-vue-next'
import { storeQuery } from '@/core/catalog'
import { readPages,doc } from '@/core/rpc'
import { saveSheet } from '@/core/export'
import { type AccountEntry,type Profile } from '@/core/club'
import { payments } from '@/core/labels'
import { useAction } from '@/core/notices'
import { today } from '@/core/station'
import { fromMinor,money,shortDate } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import DateRange from '@/shared/DateRange.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{person:Profile}>()
defineEmits<{close:[]}>()
const {perform,working,reason}=useAction()
const start=ref(today.value.slice(0,7)+'-01')
const end=ref(today.value)
const entries=shallowRef<AccountEntry[]>([])
const unit=props.person.currency
function load() {
  perform(async()=>{
    const rows:AccountEntry[]=[]
    for await (const batch of readPages<AccountEntry>(doc('members',props.person.id,'wallet'),storeQuery())) {
      rows.push(...batch.items)
    }
    entries.value=rows
  },true)
}
const summary=computed(()=>{
  const rows=entries.value.filter(r=>shortDate(r.created_at)>=start.value && shortDate(r.created_at)<=end.value)
  return ['cash','card','wallet'].map(key=>{
    const journal=rows.filter(r=>r.method===key)
    const sum=(kind:string)=>journal.filter(r=>r.kind===kind).reduce((s,r)=>s+r.delta,0)
    const topups=sum('topup')
    const returned=-sum('withdraw')
    const reversal=sum('reversal')
    return {
      method:payments[key],topups,returned,reversal:Math.abs(reversal),
      net:topups-returned-reversal,
    }
  })
})
const total=computed(()=>summary.value.reduce((s,r)=>s+r.net,0))
function save() {
  saveSheet('储值收支_'+props.person.id+'_'+end.value,['支付渠道','币种','充值','退款','撤销','净收款'],
    summary.value.map(r=>[r.method,unit,...[r.topups,r.returned,r.reversal,r.net].map(x=>fromMinor(x,unit))]))
}
onMounted(load)
</script>

<template>
  <Modal title="储值收支" :subtitle="person.name+' · '+person.id+' · '+unit" size="lg" @close="$emit('close')">
    <div class="stack-wide">
      <DateRange v-model:from="start" v-model:to="end" presets/>
      <AsyncState :loading="working" :error="reason" @retry="load">
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>支付渠道</th><th class="num">充值</th><th class="num">退款</th><th class="num">撤销</th><th class="num">净收款</th></tr></thead>
            <tbody>
              <tr v-for="r in summary" :key="r.method">
                <td>{{ r.method }}</td><td class="num">{{ money(r.topups,unit) }}</td>
                <td class="num">{{ money(r.returned,unit) }}</td><td class="num">{{ money(r.reversal,unit) }}</td>
                <td class="num weight">{{ money(r.net,unit) }}</td>
              </tr>
            </tbody>
            <tfoot><tr><td colspan="4">合计净收款</td><td class="num">{{ money(total,unit,true) }}</td></tr></tfoot>
          </table>
        </div>
        <p class="gloss">按原支付渠道汇总充值、撤销和储值退款。不含储值消费、售后退款、合并转账与期初余额。</p>
      </AsyncState>
    </div>
    <template #actions>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button class="btn-primary" :disabled="working || !!reason" @click="save"><Download :size="16"/>导出收支</button>
    </template>
  </Modal>
</template>
