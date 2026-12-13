<script setup lang="ts">
import { ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { doc, post } from '@/core/rpc'
import { useAction,notify } from '@/core/notices'
import { entries } from '@/core/labels'
import { qty,stamp } from '@/core/format'
import { depot,operator } from '@/core/station'
import DepotScope from '@/shared/DepotScope.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import { depotQuery } from '../stock/stock'
import { type VendorClaim,claimStates,claimMethods } from './purchase'
import { useVendors } from './book'
import PurchaseCard from './PurchaseCard.vue'

const {read}=useJump()
const {perform,working,reason}=useAction()
const state=ref(read('status'))
const supplier=ref(read('supplier'))
const order=ref(read('purchase'))
const selected=ref<VendorClaim>()
const related=ref('')
const method=ref('rebate')
const feed=useList<VendorClaim>('vendor-claims',()=>({
  ...depotQuery(),status:state.value,purchase_id:order.value,supplier_id:supplier.value,
}))
const {value,name}=useVendors(feed.items)
function settle(row:VendorClaim) {
  selected.value = row
  reason.value=''
  method.value='rebate'
}
function save() {
  perform(async()=>{
    const result = await post<VendorClaim>(doc('vendor-claims',selected.value!.id,'settle'),{
      operator:operator.value,method:method.value,
    })
    notify('退供已销账', result.id+' · '+claimMethods[method.value])
    selected.value=undefined
    feed.refresh()
  },true)
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>退供与结算</h1><p>{{ depot.name }}　·　采购退货、折抵及退款核对</p></div>
      <div class="actions">
        <DepotScope/>
        <RouterLink class="btn-primary" to="/hq/sourcing">查看采购订单</RouterLink>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!state" @click="state=''">全部退供单</button>
        <button v-for="([title],key) in claimStates" :key="key" :aria-pressed="state===key" @click="state=String(key)">{{ title }}</button>
      </div>
      <div class="tools">
        <input v-model.trim="order" placeholder="完整采购单号" aria-label="完整采购单号">
        <input v-model.trim="supplier" placeholder="供应商编码" aria-label="供应商编码">
        <button class="btn-link" @click="order=supplier=''">清除</button>
        <button class="btn-icon push" title="刷新" @click="feed.refresh"><RefreshCw :size="16"/></button>
      </div>
      <RecordSet :source="feed" scroll v-slot="{items}" label="没有符合条件的退供单" hint="采购退货后可在此办理销账">
        <table class="grid-table">
          <thead><tr><th>退供单号</th><th>供应商 / 采购单</th><th>货号</th><th>原因</th>
            <th class="num">数量</th><th class="num">退供金额</th><th>状态</th><th class="stick">操作</th></tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
              <td><div class="main-item">{{ name(r) }}</div><DocRef :code="r.purchase_id" link @open="related=r.purchase_id"/></td>
              <td class="mono">{{ r.sku }}</td>
              <td class="memo">{{ r.reason }}</td>
              <td class="num">{{ qty(r.qty_milli) }}</td>
              <td class="num weight">{{ value(r,r.amount) }}</td>
              <td>
                <StateTag :value="r.status" :terms="claimStates"/>
                <span class="aux" v-if="r.method">{{ claimMethods[r.method] }} · {{ stamp(r.settled_at) }}</span>
              </td>
              <td class="stick fit">
                <button v-if="r.status==='open'" class="btn-link" @click="settle(r)">销账</button>
                <button v-else class="btn-link" @click="related=r.purchase_id">原单</button>
              </td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <PurchaseCard v-if="related" :id="related" @close="related=''" @changed="feed.refresh"/>
    <Modal
      v-if="selected" title="退供销账" :subtitle="selected.id+' · '+name(selected)"
      submit="确认销账" :pending="working" :error="reason" @submit="save" @close="selected=undefined"
    >
      <div class="stack-wide">
        <dl class="detail-grid">
          <div><dt>货号</dt><dd>{{ selected.sku }}</dd></div>
          <div><dt>退回数量</dt><dd>{{ qty(selected.qty_milli) }}</dd></div>
          <div><dt>退回原由</dt><dd>{{ selected.reason }}</dd></div>
          <div><dt>经办人</dt><dd>{{ selected.operator }}</dd></div>
          <div class="span-all"><dt>待销账金额</dt><dd class="price">{{ value(selected,selected.amount) }}</dd></div>
        </dl>
        <label class="field">
          <span>销账方式</span>
          <select v-model="method">
            <option v-for="m in entries(claimMethods)" :key="m.key" :value="m.key">{{ m.label }}</option>
          </select>
        </label>
        <p class="notch" v-if="method==='replace'">补货到仓后，另按实际到货办理收货手续。</p>
      </div>
    </Modal>
  </main>
</template>
