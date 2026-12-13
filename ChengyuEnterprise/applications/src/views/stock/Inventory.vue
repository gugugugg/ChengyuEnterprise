<script setup lang="ts">
import { computed, ref } from 'vue'
import { Filter, Plus, RefreshCw, X } from 'lucide-vue-next'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { money, qty, stamp } from '@/core/format'
import { depot, depotCurrency, depotId, today } from '@/core/station'
import { useAction } from '@/core/notices'
import DocRef from '@/shared/DocRef.vue'
import Download from '@/shared/Download.vue'
import DepotScope from '@/shared/DepotScope.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StockDetail from './StockDetail.vue'
import StockChange from './StockChange.vue'
import {
  inventoryColumns, depotQuery, busyQty, type Stock, type Overview, findStock,
  valuation, purchasingRoute, byWarehouse,
} from './stock'

const { read, move } = useJump()
const tab = ref(read('tab'))
const tabs = [
  { value:'', name:'全部库存' },
  { value:'low', name:'低库存' },
  { value:'reserved', name:'有预留' },
  { value:'blocked', name:'有冻结' },
]
const kinds = useRead<string[]>('categories')
const summary = useRead<Overview>('stock/overview',depotQuery)
const category = ref(read('category'))
const bin = ref(read('bin'))
const sort = ref(tab.value === 'low' ? 'low' : '')
const active = ref(false)
const additional = ref(Boolean(bin.value))
const showCosts = ref(localStorage.getItem('inventory.with-cost') === '1')
const feed = useList<Stock>('stock', () => ({
  ...depotQuery(),
  ...(tab.value ? { [tab.value]:true } : {}),
  active: active.value || undefined,
  category: category.value,
  bin: bin.value,
  sort: sort.value,
}))
feed.search.value = read('q') || read('sku')
feed.find()
const selection = ref<Stock>()
const change = ref<'loss'|'count'|'threshold'>()
const {perform} = useAction()
const value = computed(() => summary.data.value)
const available = computed(() => value.value ?
  value.value.on_hand_milli - value.value.blocked_milli - value.value.reserved_milli : undefined)

function open(row: Stock, mode?: 'loss'|'count'|'threshold') {
  selection.value = row
  change.value = mode
}
function setTab(value: string) {
  if (!sort.value && value === 'low') sort.value = 'low'
  tab.value = value
}
function reload() {
  feed.refresh()
  summary.refresh()
}
function apply() {
  if (change.value) {
    change.value = undefined
    selection.value = undefined
  }
  reload()
}
function saveCosts() {
  localStorage.setItem('inventory.with-cost',showCosts.value?'1':'0')
}
function clearFilters() {
  category.value = ''
  bin.value = ''
  active.value = false
  sort.value = ''
  feed.search.value = ''
  tab.value = ''
  feed.find()
}
if (read('detail')) perform(async () => open(await findStock(read('detail'))))
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>库存与补货</h1><p>{{ depot.name }}　·　金额单位 {{ depotCurrency }}</p></div>
      <div class="actions">
        <DepotScope />
        <button class="btn" @click="move(byWarehouse()?'/warehouse/planning':'/hq/planning',{category,bin,q:feed.q.value})">测算需求</button>
        <Download
          path="stock" :query="feed.params.value"
          :file="'库存清单_'+depotId+'_'+today" :columns="inventoryColumns"
        />
        <button class="btn-primary" @click="move(purchasingRoute(),{new:1})"><Plus :size="17"/>开采购单</button>
      </div>
    </header>
    <section class="surface">
      <dl class="ribbon">
        <div><dt>全仓账面存量</dt><dd>{{ qty(value?.on_hand_milli) }}</dd></div>
        <div><dt>可用</dt><dd class="accent">{{ qty(available) }}</dd></div>
        <div><dt>已预留</dt><dd>{{ qty(value?.reserved_milli) }}</dd></div>
        <div><dt>质量冻结</dt><dd>{{ qty(value?.blocked_milli) }}</dd></div>
        <div><dt>库存金额</dt><dd>{{ money(value?.value,depotCurrency) }}</dd></div>
      </dl>
      <div class="tabs">
        <button v-for="t in tabs" :key="t.value" :aria-pressed="t.value===tab" @click="setTab(t.value)">
          {{ t.name }}<span v-if="t.value==='low' && value" class="tally">{{ value.low }}</span>
        </button>
      </div>
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="商品、货号或条码" @submit="feed.find" />
        <select v-model="category" aria-label="商品分类">
          <option value="">全部分类</option>
          <option v-for="item in kinds.data.value" :key="item">{{ item }}</option>
        </select>
        <select v-model="sort" aria-label="排序方式">
          <option value="">按货号</option>
          <option value="low">按补货缺口</option>
          <option value="location">按主货位</option>
          <option value="value">库存金额降序</option>
          <option value="updated">最近更新</option>
        </select>
        <button class="btn" :class="{ accent: additional || bin || active }" @click="additional=!additional">
          <Filter :size="15"/>更多筛选
        </button>
        <label class="option push">
          <input v-model="showCosts" type="checkbox" @change="saveCosts">
          显示成本
        </label>
        <button class="btn-icon" aria-label="刷新" @click="reload">
          <RefreshCw :size="16" :class="{busy:feed.loading.value}" />
        </button>
      </div>
      <div v-if="additional" class="tools extra">
        <label class="field-inline">主货位<input v-model.trim="bin" placeholder="货位编码"></label>
        <label class="option"><input v-model="active" type="checkbox">仅在售商品</label>
        <button class="btn-link" @click="clearFilters"><X :size="15"/>清除筛选</button>
      </div>
      <RecordSet :source="feed" v-slot="{items}" scroll hint="可以尝试减少筛选条件，或使用条码查询">
        <table class="grid-table">
          <thead>
            <tr>
              <th>商品 / 货号</th><th>主货位</th><th>单位</th>
              <th class="num">账面</th><th class="num">预留</th><th class="num">冻结</th>
              <th class="num">可用</th><th class="num">补货点</th>
              <template v-if="showCosts"><th class="num">单位成本</th><th class="num">金额</th></template>
              <th v-if="sort==='updated'">更新时间</th>
              <th class="stick">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.sku" class="clickable" @click="open(r)">
              <td>
                <div class="main-item">{{ r.name }}</div>
                <span class="aux"><DocRef :code="r.sku" label="货号"/> · {{ r.size }}</span>
              </td>
              <td class="mono">{{ r.bin }}</td>
              <td class="dim nowrap">{{ r.unit }}</td>
              <td class="num">{{ qty(r.on_hand_milli) }}</td>
              <td class="num" :class="{dim:!r.reserved_milli}">{{ qty(r.reserved_milli) }}</td>
              <td class="num" :class="{dim:!r.blocked_milli}">{{ qty(r.blocked_milli) }}</td>
              <td class="num weight" :class="busyQty(r) ? 'warning' : 'accent'">
                {{ qty(r.available_milli) }}
                <span v-if="busyQty(r)" class="aux warning">{{ busyQty(r) }}</span>
              </td>
              <td class="num">{{ qty(r.reorder_milli) }}</td>
              <template v-if="showCosts">
                <td class="num">{{ money(r.cost,depotCurrency) }}</td>
                <td class="num">{{ money(valuation(r.on_hand_milli,r.cost),depotCurrency) }}</td>
              </template>
              <td v-if="sort==='updated'" class="timestamp">{{ stamp(r.modified_at) }}</td>
              <td class="stick fit">
                <div class="row-buttons" @click.stop>
                  <button class="btn-link" @click="open(r)">详情</button>
                  <button class="btn-link" @click="open(r,'count')">盘点</button>
                  <button class="btn-link" @click="open(r,'loss')">报损</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>

    <StockChange v-if="change && selection" :stock="selection" :mode="change" @saved="apply" @close="selection=undefined"/>
    <StockDetail v-else-if="selection" :item="selection" @close="selection=undefined" @changed="reload"/>
  </main>
</template>

<style scoped>
.extra { padding-top: 0 }
</style>
