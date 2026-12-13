<script setup lang="ts">
import { ref } from 'vue'
import { ChartNoAxesCombined, Filter, RefreshCw } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { entries, movementNames } from '@/core/labels'
import { qty, quantitySign, money, fromMinor, stamp } from '@/core/format'
import { today, depot, depotCurrency, depotId } from '@/core/station'
import type { ColumnSpec } from '@/core/export'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DocRef from '@/shared/DocRef.vue'
import Download from '@/shared/Download.vue'
import MovementCard from './MovementCard.vue'
import FlowSummary from './FlowSummary.vue'
import { type StockMovement, depotQuery, movementLabel } from './stock'

const { read } = useJump()
const when = ref(read('date'))
const kind = ref(read('kind'))
const sku = ref(read('sku'))
const staff = ref('')
const reference = ref(read('ref'))
const more = ref(Boolean(sku.value || reference.value))
const selected = ref(read('id'))
const summary = ref(false)
const feed = useList<StockMovement>('stock/movements', () => ({
  ...depotQuery(), kind:kind.value, ref:reference.value, sku:sku.value, operator:staff.value, date:when.value,
}))
const columns: ColumnSpec<StockMovement>[] = [
  ['流水号',r=>r.id],
  ['时间',r=>r.created_at],
  ['仓库',r=>r.warehouse_id],
  ['业务类型',r=>movementLabel(r.kind)],
  ['关联单据',r=>r.ref],
  ['货号',r=>r.sku],
  ['商品',r=>r.name],
  ['批号',r=>r.batch],
  ['单位',r=>r.unit],
  ['变动',r=>r.delta_milli/1000],
  ['结余',r=>r.balance_milli/1000],
  ['单位成本',r=>fromMinor(r.cost,depotCurrency.value)],
  ['经办',r=>r.operator],
  ['原因',r=>r.reason],
]

function clear() {
  staff.value = sku.value = reference.value = kind.value = when.value = feed.search.value = ''
  feed.find()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>出入库流水</h1><p>{{ depot.name }}　·　按入账时间倒序</p></div>
      <div class="actions">
        <Download path="stock/movements" :query="feed.params.value" :columns="columns" :file="'库存流水_'+depotId+'_'+(when||today)"/>
        <button class="btn-primary" :disabled="!feed.total.value" @click="summary=true">
          <ChartNoAxesCombined :size="17" />收发汇总
        </button>
      </div>
    </header>
    <section class="surface">
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="商品、货号、关联单据或流水号" @submit="feed.find"/>
        <select v-model="kind" aria-label="业务类型">
          <option value="">全部业务类型</option>
          <option v-for="item in entries(movementNames)" :key="item.key" :value="item.key">{{ item.label }}</option>
        </select>
        <label class="field-inline">入账日<input v-model="when" type="date"></label>
        <button class="btn" @click="more=!more"><Filter :size="15"/>精确筛选</button>
        <button class="btn-link" @click="clear">清除</button>
        <button class="btn-icon push" aria-label="刷新" @click="feed.refresh">
          <RefreshCw :size="16" :class="{busy:feed.loading.value}"/>
        </button>
      </div>
      <div class="tools detail" v-if="more">
        <label class="field-inline">货号<input v-model.trim="sku" placeholder="完整货号"></label>
        <label class="field-inline">单据<input v-model.trim="reference" placeholder="完整关联单号"></label>
        <label class="field-inline">经办<input v-model.trim="staff" placeholder="经办人姓名"></label>
      </div>
      <RecordSet :source="feed" v-slot="{items}" scroll label="没有符合条件的出入库流水">
        <table class="grid-table">
          <thead>
            <tr>
              <th>入账时间 / 流水号</th><th>业务</th><th>商品</th><th>关联单据</th>
              <th class="num">变动</th><th class="num">结余</th><th class="num">单位成本</th>
              <th>经办</th><th class="stick">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.id">
              <td class="timestamp">
                {{ stamp(r.created_at) }}<span class="aux"><DocRef :code="r.id" label="流水号"/></span>
              </td>
              <td class="nowrap">{{ movementLabel(r.kind) }}</td>
              <td>
                <div class="main-item">{{ r.name }}</div>
                <span class="aux">{{ r.sku }} · {{ r.unit }}</span>
              </td>
              <td class="mono">{{ r.ref }}</td>
              <td class="num weight" :class="r.delta_milli<0?'warning':r.delta_milli>0?'success':''">
                {{ quantitySign(r.delta_milli) }}
              </td>
              <td class="num">{{ qty(r.balance_milli) }}</td>
              <td class="num">{{ money(r.cost,depotCurrency) }}</td>
              <td class="nowrap">{{ r.operator }}</td>
              <td class="stick fit">
                <button class="btn-link" @click.stop="selected=r.id">详情</button>
              </td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <MovementCard v-if="selected" :id="selected" @close="selected=''"/>
    <FlowSummary v-if="summary" :query="feed.params.value" @close="summary=false"/>
  </main>
</template>

<style scoped>
.detail { padding-top: 0 }
</style>
