<script setup lang="ts">
import { computed,ref } from 'vue'
import { Printer } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { notify,useAction } from '@/core/notices'
import { storeForm,storeQuery } from '@/core/catalog'
import { type InvoiceDetail,invoiceKinds,invoiceStates,printInvoice } from '@/core/invoices'
import { money,percent,qty,stamp } from '@/core/format'
import { storeName,today } from '@/core/station'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import DocRef from '@/shared/DocRef.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];open:[id:string];changed:[]}>()
const {data:r,loading,error,refresh}=useRead<InvoiceDetail>(doc('finance/invoices',props.id),storeQuery)
const operation=ref('')
const selected=ref<string[]>([])
const memo=ref('')
const {perform,working,reason}=useAction()
const eligible=computed(()=>r.value?.status==='issued'&&!r.value.original&&!r.value.credits.length)
const orders=computed(()=>Array.from(new Set(r.value?.lines.map(l=>l.ticket_id))))
const amounts=computed(()=>{
  const items=new Map<string,number>()
  for (const row of r.value?.lines||[]) {
    items.set(row.sku,(items.get(row.sku)||0)+row.total)
  }
  return items
})
const credit=computed(()=>{
  const skus=new Set(r.value?.lines.filter(l=>selected.value.includes(l.ticket_id)).map(l=>l.sku))
  return Array.from(skus).reduce((sum,key)=>sum+(amounts.value.get(key)||0),0)
})
function start() {
  memo.value=reason.value=''
  selected.value=orders.value.slice()
  operation.value='reverse'
}
async function cancel(note:string) {
  r.value=await post<InvoiceDetail>(doc('finance/invoices',props.id,'cancel'),{...storeForm(),reason:note})
  notify('发票已作废',props.id)
  emit('changed')
}
function reverse() {
  perform(async()=>{
    const note=await post<InvoiceDetail>(doc('finance/invoices',props.id,'reverse'),{
      ...storeForm(),reason:memo.value.trim(),orders:selected.value,
    })
    notify('已开具红字发票',note.id)
    emit('changed')
    emit('open',note.id)
  },true)
}
</script>

<template>
  <Modal title="发票详情" :subtitle="id" drawer size="lg" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack-wide" v-if="r">
        <div class="row-between wrap">
          <div class="row-tight"><StateTag :value="r.status" :terms="invoiceStates"/><h2>{{ r.title }}</h2></div>
          <DocRef :code="r.id" label="发票号"/>
        </div>
        <dl class="ribbon">
          <div><dt>价税合计 · {{ r.currency }}</dt><dd :class="{negative:r.total<0}">{{ money(r.total,r.currency,true) }}</dd></div>
          <div><dt>金额</dt><dd>{{ money(r.amount,r.currency) }}</dd></div>
          <div><dt>税额</dt><dd>{{ money(r.tax,r.currency) }}</dd></div>
        </dl>
        <dl class="detail-grid three">
          <div><dt>开具门店</dt><dd>{{ storeName(r.store_id) }}</dd></div>
          <div><dt>种类</dt><dd>{{ invoiceKinds[r.kind] }}</dd></div>
          <div><dt>开票时间</dt><dd>{{ stamp(r.issued_at) }}</dd></div>
          <div><dt>纳税识别号</dt><dd>{{ r.tax_no||'—' }}</dd></div>
          <div><dt>接收方</dt><dd>{{ r.recipient||'—' }}</dd></div>
          <div v-if="r.original"><dt>原发票</dt><dd><DocRef :code="r.original" link @open="emit('open',r.original!)"/></dd></div>
          <div v-if="r.reason" class="span-all"><dt>调整原因</dt><dd>{{ r.reason }}</dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>商品</th><th>小票号</th><th class="num">数量</th><th class="num">税率</th><th class="num">税额</th><th class="num">价税合计</th></tr></thead>
            <tbody><tr v-for="(s,i) in r.lines" :key="i">
              <td>{{ s.name }}<span class="aux">{{ s.sku }}</span></td>
              <td><RouterLink class="btn-link mono" :to="{path:'/hq/orders',query:{id:s.ticket_id}}">{{ s.ticket_id }}</RouterLink></td>
              <td class="num">{{ qty(s.qty_milli) }}</td><td class="num">{{ percent(s.tax_bp) }}</td>
              <td class="num">{{ money(s.tax,r.currency) }}</td><td class="num">{{ money(s.total,r.currency) }}</td>
            </tr></tbody>
          </table>
        </div>
        <section v-if="r.credits.length" class="stack">
          <h3>关联红字发票</h3>
          <div v-for="c in r.credits" :key="c.id" class="row-between">
            <DocRef :code="c.id" link @open="emit('open',c.id)"/>
            <span class="gloss">{{ stamp(c.issued_at) }}</span><strong>{{ money(c.total,r.currency,true) }}</strong>
          </div>
        </section>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <button v-if="r.status==='issued'&&r.issued_at.slice(0,7)===today.slice(0,7)" class="btn-link danger" @click="operation='cancel'">作废</button>
        <button v-if="eligible" class="btn-link" @click="start">开具红字发票</button>
        <span class="grow"/>
        <button class="btn" @click="printInvoice(r)"><Printer :size="16"/>打印明细</button>
        <button class="btn" @click="emit('close')">关闭</button>
      </template>
    </template>
  </Modal>
  <Ask v-if="operation==='cancel'" title="作废发票" :subtitle="id" submit="确认作废" danger memo="作废原因"
    :operation="cancel" @close="operation=''">
    <p>{{ r!.title }}　{{ money(r!.total,r!.currency,true) }}</p>
  </Ask>
  <Modal v-if="operation==='reverse'" title="开具红字发票" :subtitle="id" submit="确认红冲" danger
    :pending="working" :error="reason" :disabled="!selected.length||!memo.trim()" @submit="reverse" @close="operation=''">
    <div class="stack">
      <h3>选择需冲减的小票</h3>
      <label class="option" v-for="key in orders" :key="key">
        <input v-model="selected" type="checkbox" :value="key" :aria-label="'冲减'+key">
        <span class="mono grow">{{ key }}</span>
        <span class="num">{{ money(r!.lines.filter(s=>s.ticket_id===key).reduce((n,s)=>n+s.total,0),r!.currency,true) }}</span>
      </label>
      <div class="notch row-between"><span>预计冲减金额</span><strong>{{ money(credit,r!.currency,true) }}</strong></div>
      <label class="field"><span class="required">红冲原因</span><textarea v-model="memo" required rows="2"/></label>
      <p class="gloss">选中的小票将一并开具红字发票。该发票仅可办理一次红冲。</p>
    </div>
  </Modal>
</template>
