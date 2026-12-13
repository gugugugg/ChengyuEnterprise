<script setup lang="ts">
import { ref,computed } from 'vue'
import { ArrowRight, Plus, RefreshCw } from 'lucide-vue-next'
import { useList,useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { depot,depotId,today,warehouseName } from '@/core/station'
import { qty,stamp } from '@/core/format'
import type { ColumnSpec } from '@/core/export'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Download from '@/shared/Download.vue'
import { depotQuery } from './stock'
import { type TransferHeader, type RouteLoad, transferStates } from './outbound'
import DispatchForm from './DispatchForm.vue'
import TransferCard from './TransferCard.vue'

const {read,consume} = useJump()
const state = ref(read('status'))
const lane = ref(read('direction'))
const creating = ref(Boolean(read('new')))
const selected = ref(read('id'))
const feed = useList<TransferHeader>('transfers',()=>({
  ...depotQuery(), status:state.value,direction:lane.value,
}))
const transit = useRead<{routes:RouteLoad[]}>('transit/overview',depotQuery)
const directions = [['','全部调拨'],['in','调入'],['out','调出']]
const routes = computed(() => transit.data.value?.routes || [])
const columns: ColumnSpec<TransferHeader>[] = [
  ['调拨单',r=>r.id],['单据日期',r=>r.created_at],['调出仓',r=>warehouseName(r.warehouse_id)],
  ['调入仓',r=>warehouseName(r.to_warehouse_id)],['承运方',r=>r.courier],['外部单据',r=>r.reference],
  ['状态',r=>transferStates[r.status]?.[0]],['交运人',r=>r.operator],['签收时间',r=>r.received_at],
  ['签收人',r=>r.received_by],['备注',r=>r.notes],['取消原因',r=>r.reason],
]
function refresh() {
  transit.refresh()
  feed.refresh()
}
function close() {
  creating.value = false
  selected.value = ''
  if (read('new')||read('sku')||read('id')) consume('new','sku','id')
}
function created(id:string) {
  close()
  selected.value = id
  refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>跨仓调拨</h1><p>{{ depot.name }}　·　出库、分批签收与退运</p></div>
      <div class="actions">
        <Download path="transfers" :query="feed.params.value" :columns="columns" :file="'仓间调拨_'+depotId+'_'+today"/>
        <button class="btn-primary" @click="creating=true"><Plus :size="17"/>调拨出库</button>
      </div>
    </header>
    <div class="surface routes" v-if="routes.length">
      <h3>在途线路</h3>
      <div class="row-between wrap" v-for="route in routes" :key="route.warehouse_id+route.to_warehouse_id">
        <span class="row wrap">
          {{ warehouseName(route.warehouse_id) }}<ArrowRight :size="16"/>{{ warehouseName(route.to_warehouse_id) }}
        </span>
        <span>{{ route.loads }} 单　·　待签收 <b>{{ qty(route.remaining_milli) }}</b></span>
      </div>
    </div>
    <section class="surface">
      <div class="tabs">
        <button v-for="[value,label] in directions" :key="value" :aria-pressed="lane===value" @click="lane=value">{{ label }}</button>
      </div>
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="单号、外部单据或交运人" @submit="feed.find"/>
        <select v-model="state" aria-label="调拨状态">
          <option value="">全部状态</option>
          <option v-for="([label],code) in transferStates" :key="code" :value="code">{{ label }}</option>
        </select>
        <button class="btn-icon push" aria-label="刷新" @click="refresh"><RefreshCw :size="16"/></button>
      </div>
      <RecordSet :source="feed" v-slot="{items}" scroll label="没有符合条件的调拨单">
        <table class="grid-table">
          <thead>
            <tr><th>调拨单 / 出库时间</th><th>方向</th><th>调出仓</th><th>调入仓</th><th>交运人</th>
              <th>承运方</th><th>状态</th><th class="stick">操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.id">
              <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
              <td><span class="tag" :class="r.warehouse_id===depotId?'blue':'teal'">{{ r.warehouse_id===depotId?'调出':'调入' }}</span></td>
              <td class="nowrap">{{ warehouseName(r.warehouse_id) }}</td>
              <td class="nowrap">{{ warehouseName(r.to_warehouse_id) }}</td>
              <td class="nowrap">{{ r.operator }}</td>
              <td>{{ r.courier || '—' }}</td>
              <td><StateTag :value="r.status" :terms="transferStates"/></td>
              <td class="stick fit"><button class="btn-link">{{ r.status==='transit'?'查看与签收':'详情' }}</button></td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <DispatchForm v-if="creating" :sku="read('sku')" @close="close" @created="created"/>
    <TransferCard v-if="selected" :id="selected" @close="close" @changed="refresh"/>
  </main>
</template>

<style scoped>
.routes { padding: 16px var(--space); display: grid; gap: 9px }
.routes .row-between { color: var(--text); font-size: 13px }
</style>
