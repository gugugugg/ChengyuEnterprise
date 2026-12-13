<script setup lang="ts">
import { computed } from 'vue'
import { Check,Gift,Printer } from 'lucide-vue-next'
import { type Receipt,printReceipt } from '@/core/trade'
import { type StationSettings,storeName } from '@/core/station'
import { payments } from '@/core/labels'
import { money,stamp,qty } from '@/core/format'
import { printSheets } from '@/core/paper'
import Modal from '@/shared/Modal.vue'
import DevicePrint from '@/shared/DevicePrint.vue'
import DocRef from '@/shared/DocRef.vue'

const props=defineProps<{receipt:Receipt;settings?:StationSettings}>()
defineEmits<{close:[]}>()
const value=(n:number)=>money(n,props.receipt.currency,true)
const paid=computed(()=>props.receipt.payments.reduce((s,p)=>s+p.amount,0))
function gift() {
  const sale=props.receipt
  const goods=new Map(sale.lines.map(r=>[r.sku,r]))
  printSheets({
    title:'礼品换货联',compact:true,
    meta:[storeName(sale.store_id),sale.id,stamp(sale.created_at)],
    columns:['商品','货号','数量'],
    rows:[...goods.values()].map(r=>[r.name,r.sku,qty(r.qty_milli)+r.unit]),
    after:['办理换货请出示此联'],
  })
}
</script>

<template>
  <Modal title="收款成功" :subtitle="stamp(receipt.created_at)+'　·　'+receipt.operator" @close="$emit('close')">
    <div class="stack">
      <div class="complete">
        <span><Check :size="25"/></span>
        <div class="grow"><small>本单应收</small><strong>{{ value(receipt.net) }}</strong></div>
        <div class="right"><small>找零</small><strong>{{ value(receipt.change) }}</strong></div>
      </div>
      <div class="stack-tight">
        <div class="row-between"><span>小票号</span><DocRef :code="receipt.id"/></div>
        <div class="row-between" v-for="(p,i) in receipt.payments" :key="i">
          <span>{{ payments[p.method] }}　<small class="subtle">{{ p.reference }}</small></span><span>{{ value(p.amount) }}</span>
        </div>
        <div class="row-between"><span>收取合计</span><strong>{{ value(paid) }}</strong></div>
        <div class="row-between" v-if="receipt.discount"><span>本次共优惠</span><span class="warning">{{ value(receipt.discount) }}</span></div>
        <div class="row-between" v-if="receipt.member_id"><span>会员 {{ receipt.member_id }}</span>
          <span>抵扣 {{ receipt.points_used }} 分　获赠 {{ receipt.earned||0 }} 分</span></div>
      </div>
      <div class="row-tight wrap">
        <DevicePrint :id="receipt.id" template="sale" :label="settings?.auto_print?'补打小票':'打印小票'" @paper="printReceipt(receipt)"/>
        <button class="btn" @click="printReceipt(receipt)"><Printer :size="16"/>本机打印</button>
        <button class="btn" @click="gift"><Gift :size="16"/>礼品换货联</button>
      </div>
    </div>
    <template #actions>
      <RouterLink class="btn-link" :to="{path:'/pos/orders',query:{id:receipt.id}}">查看交易</RouterLink>
      <span class="grow"/>
      <button class="btn-primary btn-large" autofocus @click="$emit('close')">下一单 <kbd>Enter</kbd></button>
    </template>
  </Modal>
</template>

<style scoped>
.complete { display:flex; gap:15px; align-items:center; background:var(--mist); border-radius:var(--radius); padding:22px; color:var(--port) }
.complete>span { width:44px; height:44px; background:var(--sea); color:white; display:grid; place-items:center; border-radius:50% }
.complete strong { display:block; color:var(--sea); margin-top:2px; font:600 clamp(22px,2.3vw,29px) var(--font-number) }
.complete .right strong { color:var(--ink) }
.complete small { font-size:13px }
@media(max-width:440px) {
  .complete { padding:12px; gap:6px }
  .complete>span { display:none }
}
</style>
