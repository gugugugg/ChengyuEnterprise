<script setup lang="ts">
import { ref } from 'vue'
import { ArrowRight,RefreshCw } from 'lucide-vue-next'
import { money,stamp,numeric } from '@/core/format'
import { depot,depotCurrency } from '@/core/station'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import DepotScope from '@/shared/DepotScope.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DocRef from '@/shared/DocRef.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import { depotQuery,purchasingRoute } from '../stock/stock'
import { type Review,stages } from './planning'
import DemandDesk from './DemandDesk.vue'
import ReviewPanel from './ReviewPanel.vue'

const {read,consume}=useJump()
const active=ref(read('id'))
const tab=ref(active.value?'plans':read('view','forecast'))
const state=ref('')
const clerk=ref('')
const sku=ref('')
const reviews=useList<Review>('planning/reviews',()=>({
  ...depotQuery(),stage:state.value,author:clerk.value,sku:sku.value,
}),{enabled:()=>tab.value==='plans'})
function inspect(key:string) {
  active.value=key
  tab.value='plans'
}
function back() {
  active.value=''
  if(read('id')) consume('id')
  reviews.refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>补货计划</h1><p>{{ depot.name }}　·　{{ depotCurrency }}　·　按采购和调拨分批下发</p></div>
      <div class="actions">
        <DepotScope/>
        <RouterLink class="btn" :to="purchasingRoute()">采购订单<ArrowRight :size="15"/></RouterLink>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="tab==='forecast'" @click="tab='forecast'">需求测算</button>
        <button :aria-pressed="tab==='plans'" @click="tab='plans'">审议与执行</button>
      </div>
      <DemandDesk v-if="tab==='forecast'" @created="inspect"/>
      <template v-else>
        <div class="tools">
          <SearchInput v-model="reviews.search.value" placeholder="单号或计划名称" @submit="reviews.find"/>
          <select v-model="state" aria-label="计划状态"><option value="">全部状态</option>
            <option v-for="([label],k) in stages" :key="k" :value="k">{{ label }}</option>
          </select>
          <input v-model.trim="sku" placeholder="包含货号" aria-label="包含货号">
          <input v-model.trim="clerk" placeholder="制单人" aria-label="制单人">
          <button class="btn-icon push" title="刷新" @click="reviews.refresh"><RefreshCw :size="16"/></button>
        </div>
        <RecordSet :source="reviews" v-slot="{items}" scroll label="尚无相符计划，请先测算商品需求">
          <table class="grid-table">
            <thead><tr>
              <th>名称 / 单号</th><th>测算日期</th><th>制单人</th><th class="num">行数</th><th class="num">修改行</th>
              <th class="num">采购额度</th><th class="num">送审金额</th><th>状态</th><th>更新时间</th><th class="stick fit"></th>
            </tr></thead>
            <tbody><tr v-for="r in items" :key="r.id" @click="inspect(r.id)" class="clickable">
              <td><div class="main-item">{{ r.name }}</div><DocRef :code="r.id"/></td>
              <td>{{ r.as_of }}</td><td>{{ r.author }}</td><td class="num">{{ numeric(r.items) }}</td><td class="num">{{ numeric(r.edits) }}</td>
              <td class="num">{{ money(r.ceiling,r.currency) }}</td><td class="num">{{ money(r.signed_amount,r.currency) }}</td>
              <td><StateTag :value="r.stage" :terms="stages"/></td><td class="timestamp">{{ stamp(r.updated) }}</td>
              <td class="stick fit"><button class="btn-link" @click.stop="inspect(r.id)">查看计划</button></td>
            </tr></tbody>
          </table>
        </RecordSet>
      </template>
    </section>
    <ReviewPanel v-if="active" :id="active" :key="active" @close="back" @open="inspect"/>
  </main>
</template>
