<script setup lang="ts">
import {ref} from 'vue'
import { ClipboardPlus, RefreshCw } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { depot } from '@/core/station'
import { stamp } from '@/core/format'
import DocRef from '@/shared/DocRef.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import { depotQuery } from '../stock/stock'
import { type ReceiptRow } from './purchase'
import { useVendors } from './book'
import GoodsNote from './GoodsNote.vue'
import PurchaseCard from './PurchaseCard.vue'

const {read}=useJump()
const supplier=ref(read('supplier'))
const order=ref(read('purchase'))
const staff=ref('')
const selected=ref(read('id'))
const purchase=ref('')
const feed=useList<ReceiptRow>('receipts',()=>({
  ...depotQuery(),purchase_id:order.value,supplier_id:supplier.value,operator:staff.value,
}))
const {value}=useVendors(feed.items)
function clear() {
  supplier.value=order.value=staff.value=feed.search.value=''
  feed.find()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>收货记录</h1><p>{{ depot.name }}　·　采购验收入库</p></div>
      <RouterLink class="btn-primary" to="/warehouse/purchases?status=open"><ClipboardPlus :size="16"/>待收明细</RouterLink>
    </header>
    <section class="surface">
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="入库单、采购单或运单号" @submit="feed.find"/>
        <input v-model.trim="supplier" placeholder="供应商编码" aria-label="供应商编码">
        <input v-model.trim="staff" placeholder="验收人" aria-label="验收人">
        <button class="btn-link" @click="clear">清除</button>
        <button class="btn-icon push" title="刷新" @click="feed.refresh"><RefreshCw :size="16"/></button>
      </div>
      <div v-if="order" class="scope-note">仅看采购单 {{ order }}</div>
      <RecordSet :source="feed" scroll v-slot="{items}" label="暂无符合条件的入库单" hint="在采购订单内登记收货即可生成入库单">
        <table class="grid-table">
          <thead>
            <tr><th>入库单号</th><th>供货方</th><th>采购单 / 运单</th><th>验收人</th>
              <th class="num">实收金额</th><th class="num">拒收金额</th><th class="stick">操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td><DocRef :code="r.id" link @open="selected=r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
              <td><div class="main-item">{{ r.supplier_name }}</div><span class="aux">{{ r.supplier_id }}</span></td>
              <td><DocRef :code="r.purchase_id" link @open="purchase=r.purchase_id"/><span class="aux">{{ r.waybill || '—' }}</span></td>
              <td class="nowrap">{{ r.operator }}</td>
              <td class="num weight">{{ value(r,r.accepted_cost) }}</td>
              <td class="num" :class="{warning:r.rejected_cost}">{{ value(r,r.rejected_cost) }}</td>
              <td class="stick fit">
                <div class="row-buttons">
                  <button class="btn-link" @click="selected=r.id">入库单</button>
                  <RouterLink class="btn-link" :to="{path:'/warehouse/lots',query:{receipt:r.id}}">批次</RouterLink>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <GoodsNote v-if="selected" :id="selected" @close="selected=''"/>
    <PurchaseCard v-if="purchase" :id="purchase" @close="purchase=''" @changed="feed.refresh"/>
  </main>
</template>
