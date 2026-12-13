<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, shortName } from '@/core/district'
import { marks } from '@/core/aftercare'
import { qty, stamp, money, type Currency } from '@/core/format'
import { useRead } from '@/core/lists'
import AsyncState from '@/shared/AsyncState.vue'
import LogSteps from '@/shared/LogSteps.vue'
import SlipData from '@/shared/SlipData.vue'

interface Lineage {
  origin:{label:string;home:string;id:string}
  receipt:{ticket:string;net:number;refunded:number;held:number;remaining:number}
  refunds:{id:string;store_id:string;refund_no:string;amount:number;issued:string}[]
  returned:{transfer_no:string;sku:string;lot:string;warehouse:string;occurred:string;qty:number}[]
  journals:Record<string,unknown>[]
  local:Record<string,unknown>
  register:{
    role:string;outlet:string;issuer:string;reference:string;submitted:string;notes?:string
  }[]
}

const props=defineProps<{code:string;unit:Currency}>()
const {data:file,error,loading,refresh}=useRead<Lineage>(()=>'agency/requests/'+props.code+'/trace',current())
const side=ref('region')
const events=computed(()=>[...(file.value?.register||[])].reverse().map(r=>({
  what:marks[r.role]||r.role,who:shortName(r.outlet)+' · '+r.issuer,when:r.submitted,note:r.notes||r.reference,
})))
</script>

<template>
  <AsyncState :loading="loading" :error="error" @retry="refresh">
    <div v-if="file" class="stack">
      <div class="segments">
        <button v-for="[k,name] of [['region','地区交接'],['branch','本地记录'],['access','经办流水']]"
          :aria-pressed="side===k" :key="k" @click="side=k">{{name}}</button>
      </div>
      <template v-if="side==='region'">
        <dl class="slip-rows">
          <dt>受托通知</dt><dd>{{file.origin.label}} · {{file.origin.id}}</dd>
          <dt>原销售票</dt><dd>{{file.receipt.ticket}}　{{money(file.receipt.net,unit,true)}}</dd>
          <dt>已退 / 占用 / 可退</dt><dd>
            {{money(file.receipt.refunded,unit)}} / {{money(file.receipt.held,unit)}} / {{money(file.receipt.remaining,unit)}}
          </dd>
        </dl>
        <h3>各店已交接退款</h3>
        <section class="surface" v-if="file.refunds.length">
          <div v-for="r in file.refunds" :key="r.id+r.refund_no" class="body-line">
            <span>{{shortName(r.store_id)}} · {{r.refund_no}}<small class="aux">{{r.id}}</small></span>
            <span>{{stamp(r.issued)}}</span><strong>{{money(r.amount,unit,true)}}</strong>
          </div>
        </section>
        <p v-else class="gloss">暂无已交接退款。</p>
        <h3>退货收发记录</h3>
        <section class="surface" v-if="file.returned.length">
          <div v-for="r in file.returned" :key="r.transfer_no" class="body-line">
            <span>{{r.warehouse}} · {{r.sku}}<small class="aux">{{r.transfer_no}}</small></span>
            <span>{{r.lot}} · {{stamp(r.occurred)}}</span><strong>{{qty(r.qty)}}</strong>
          </div>
        </section>
        <p v-else class="gloss">暂无已交接退货入库。</p>
        <h3>凭证</h3>
        <SlipData v-for="(r,i) in file.journals" :key="i" :data="r" :unit="unit" />
        <p v-if="!file.journals.length" class="gloss">暂无已交接凭证。</p>
      </template>
      <SlipData v-else-if="side==='branch'" :data="file.local" :unit="unit"
        :fields="{stock:'收发记录',vouchers:'会计凭证',refunds:'退款单',cases:'售后工单',invoices:'销售发票',changes:'变更'}" />
      <LogSteps v-else :events="events"/>
    </div>
  </AsyncState>
</template>
