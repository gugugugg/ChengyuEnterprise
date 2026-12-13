<script setup lang="ts">
import { computed,ref } from 'vue'
import { useRouter } from 'vue-router'
import { Download } from 'lucide-vue-next'
import { type WarehouseRow,exportBalances } from './balance'
import { useRead } from '@/core/lists'
import { numeric,percent,money,qty,regions,units } from '@/core/format'
import { chooseDepot,today } from '@/core/station'
import AsyncState from '@/shared/AsyncState.vue'

const router=useRouter()
const {data,loading,error,refresh}=useRead<WarehouseRow[]>('reports/inventory/warehouses')
const selector=ref('')
const rows=computed(()=>(data.value||[]).filter(r=>!selector.value||r.currency===selector.value))
function choose(r:WarehouseRow) {
  chooseDepot(r.id)
  router.push('/hq/inventory')
}
function download() {
  exportBalances('分仓存货_'+today.value,'仓库',rows.value.map(r=>({...r,code:r.id})))
}
</script>

<template>
  <div class="tools">
    <select v-model="selector" aria-label="本位币">
      <option value="">全部币种</option><option v-for="(v,k) in units" :key="k" :value="k">{{ v }} · {{ k }}</option>
    </select>
    <span class="grow"/><button class="btn" @click="download" :disabled="!rows.length"><Download :size="16"/>导出分仓数据</button>
  </div>
  <AsyncState :error="error" :loading="loading" :empty="!rows.length" @retry="refresh">
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr><th>仓库</th><th>地区</th><th>本位币</th><th class="num">品项</th><th class="num">库存成本</th>
          <th class="num">零售总额</th><th class="num">预计毛利率</th><th class="num">账面</th>
          <th class="num">可用率</th><th class="num">低库存品项</th><th class="num">零库存品项</th></tr></thead>
        <tbody><tr v-for="r in rows" :key="r.id">
          <td><button class="btn-link" @click="choose(r)">{{ r.name }}</button><span class="aux mono">{{ r.id }}</span></td>
          <td>{{ regions[r.region] }}</td><td>{{ r.currency }}</td><td class="num">{{ numeric(r.products) }}</td>
          <td class="num weight">{{ money(r.value,r.currency) }}</td><td class="num">{{ money(r.retail,r.currency) }}</td>
          <td class="num">{{ percent(r.margin_bp) }}</td><td class="num">{{ qty(r.qty_milli) }}</td>
          <td class="num">{{ percent(r.availability_bp) }}</td><td class="num">{{ numeric(r.low_stock) }}</td>
          <td class="num">{{ numeric(r.empty) }}</td>
        </tr></tbody>
      </table>
    </div>
  </AsyncState>
</template>
