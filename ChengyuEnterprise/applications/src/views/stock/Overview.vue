<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ArrowDownLeft, ArrowUpRight, ArrowRight, Boxes, ChevronRight, CirclePlus, ClipboardCheck,
  PackageOpen, RefreshCw, ScanBarcode, ShoppingBasket, Truck, Waypoints,
} from 'lucide-vue-next'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { depot, depotCurrency, today } from '@/core/station'
import { dayLabel, money, numeric, qty, quantitySign, ratio, timeOf, stamp } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import { depotQuery, movementLabel, type Overview, type StockMovement, type Lot } from './stock'

const {move} = useJump()
const {data, refresh, loading, error} = useRead<Overview>('stock/overview',depotQuery)
const inbound = useList('transfers', () => ({...depotQuery(),direction:'in',status:'transit'}), {size:1})
const open = useList('stock/reservations', () => ({...depotQuery(),status:'held'}), {size:1})
const expiring = useList<Lot>('stock/lots', () => ({...depotQuery(),days:8}), {size:1})
const movements = useList<StockMovement>('stock/movements',depotQuery, {size:7})
const measure = ref<'value' | 'products'>('value')
const categories = computed(() => {
  const list = data.value?.by_category || []
  const total = data.value?.[measure.value] || 0
  const groups = [...list].sort((a,b) => b[measure.value] - a[measure.value])
  const max = groups[0]?.[measure.value] || 0
  return groups.slice(0,7).map(row => ({
    ...row,
    width: ratio(row[measure.value], max),
    share: ratio(row[measure.value], total),
  }))
})
const current = ref('')
const queue = computed(() => [
  { name:'采购待收', unit:'单', icon:PackageOpen, count:data.value?.open_orders, to:'purchases?status=open' },
  { name:'调拨待签', unit:'单', icon:Truck, count:inbound.data.value?.total, to:'transfers?direction=in&status=transit' },
  { name:'预留待拣', unit:'行', icon:ScanBarcode, count:open.data.value?.total, to:'picks?status=held' },
  { name:'七日内到期', unit:'批', icon:ClipboardCheck, count:expiring.data.value?.total, to:'lots?days=8' },
])
function reload() {
  refresh()
  for (const source of [inbound, open, expiring, movements]) source.refresh()
}

function search() {
  move('/warehouse/inventory',{q:current.value.trim()})
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div>
        <h1>仓库作业台</h1>
        <p>{{ today }}　{{ dayLabel(today) }}　·　{{ depot.name }}</p>
      </div>
      <div class="actions">
        <button class="btn" @click="reload"><RefreshCw :size="16" :class="{ busy: loading }" />刷新</button>
        <RouterLink to="/warehouse/cycles?new=1" class="btn"><ClipboardCheck :size="17"/>发起盘点</RouterLink>
        <RouterLink to="/warehouse/purchases?new=1" class="btn-primary"><CirclePlus :size="17" />新建采购单</RouterLink>
      </div>
    </header>

    <div class="two-col">
      <article class="total">
        <svg aria-hidden="true" viewBox="0 0 370 185" class="warehouse">
          <g fill="none" stroke="#8ad5d4" stroke-width="1.15" stroke-linejoin="round">
            <path opacity=".45" d="M-2 175L338 56 M30 187L355 72 M93 188L380 87 M163 186L369 113 M216 180L367 133 M45 68L364 186 M112 76L365 168 M189 80L366 145"/>
            <g fill="#195568">
              <path d="M118 107V58l82-29 40 15 48-17 39 15v51l-91 34-46-16-24 11Z"/>
              <path fill="#227285" d="M118 58l43-31 85-29 32 14-43 32-43 31-31-10Z"/>
              <path fill="#317f8c" d="M183 80l42-31 85-29 40 15-47 32-46 32Z"/>
              <path fill="#125061" d="M118 58l43-31 40 16v45l-35 34-48-15Z"/>
              <path fill="#1d6376" d="M179 129V80l46-31 42 15v52l-45 29Z"/>
              <path fill="#174c60" d="M267 64l83-29v50l-83 31ZM267 64l-46 32v49l46-29Z"/>
              <path d="M192 80l18 7v36l-18-8zm-65-19 19 7v35l-19-7zm24 9 17 6v35l-17-7z"/>
              <path d="M195 86l12 5m-12 3 12 5m-12 3 12 5m-12 3 12 5M131 69l12 5m-12 3 12 5m-12 3 12 5M154 78l11 4m-11 4 11 4m-11 4 11 4"/>
            </g>
            <path d="M280 73l60-21v7l-60 21zm0 18 60-21v7l-60 21zM233 96l23-17v19l-23 17z"/>
            <path d="m81 123 15-6 18 7v19l-15 6-18-7zm0 0 18 7 15-6m-15 6v19M249 146l18-7 17 7v21l-18 7-17-7zm0 0 17 7 18-7m-18 7v21"/>
          </g>
        </svg>
        <div class="stock-head">
          <span>在库总值　{{ depotCurrency }}</span>
          <strong>{{ money(data?.value,depotCurrency) }}</strong>
        </div>
        <div class="stock-status">
          <RouterLink to="/warehouse/inventory">
            <span>库存品种</span><b>{{ numeric(data?.products) }}</b>
          </RouterLink>
          <RouterLink to="/warehouse/inventory?tab=low">
            <span>触及补货点</span><b>{{ numeric(data?.low) }}</b>
          </RouterLink>
          <RouterLink to="/warehouse/inventory?tab=blocked">
            <span>冻结量</span><b>{{ qty(data?.blocked_milli) }}</b>
          </RouterLink>
        </div>
      </article>

      <article class="surface">
        <div class="section-heading">
          <h2>待办清单</h2>
          <RouterLink class="btn-link" to="/warehouse/tasks">任务中心<ChevronRight :size="14"/></RouterLink>
        </div>
        <div class="queue">
          <RouterLink v-for="job in queue" :key="job.name" :to="'/warehouse/'+job.to">
            <component :is="job.icon" :size="19" />
            <span>{{ job.name }}</span>
            <span class="push num"><b>{{ numeric(job.count) }}</b>{{ job.unit }}</span>
            <ChevronRight :size="15"/>
          </RouterLink>
        </div>
      </article>
    </div>

    <form class="surface locate" @submit.prevent="search">
      <label><ScanBarcode :size="20"/><input v-model="current" aria-label="查询库存" placeholder="扫码或输入品名、货号"></label>
      <button class="btn-primary">查库存<ArrowRight :size="16" /></button>
      <span class="separator" />
      <RouterLink to="/warehouse/transfers?new=1" class="btn-muted"><Waypoints :size="17"/>跨仓调拨</RouterLink>
      <RouterLink to="/warehouse/picks?new=1" class="btn-muted"><ShoppingBasket :size="17"/>预留商品</RouterLink>
      <RouterLink to="/warehouse/lots?trace=1" class="btn-muted"><Boxes :size="17"/>批次追溯</RouterLink>
    </form>

    <div class="two-col bottom">
      <article class="surface">
        <div class="section-heading">
          <h2>库存结构</h2>
          <div class="segments">
            <button :aria-pressed="measure==='value'" @click="measure='value'">按金额</button>
            <button :aria-pressed="measure==='products'" @click="measure='products'">按品种</button>
          </div>
        </div>
        <AsyncState :loading="loading" :error="error" :empty="!categories.length" @retry="refresh">
          <div class="dist pad">
            <div class="dist-head">
              <span>品类</span>
              <span>前七类 · 共 {{ data?.by_category.length }} 类</span>
              <span class="num">{{ measure==='value' ? '金额 / '+depotCurrency : '品种数' }}</span>
              <span class="num">占比</span>
            </div>
            <RouterLink
              v-for="item in categories" :key="item.category"
              :to="{path:'/warehouse/inventory',query:{category:item.category}}"
            >
              <span class="truncate">{{ item.category }}</span>
              <span class="bar"><i :style="{width:item.width+'%'}"/></span>
              <span class="num weight">{{ measure==='value' ? money(item.value,depotCurrency) : numeric(item.products) }}</span>
              <span class="num subtle">{{ item.share }}%</span>
            </RouterLink>
          </div>
        </AsyncState>
      </article>

      <article class="surface">
        <div class="section-heading">
          <h2>最近出入库</h2>
          <RouterLink class="btn-link" to="/warehouse/movements">查看流水<ChevronRight :size="14" /></RouterLink>
        </div>
        <AsyncState
          :loading="movements.loading.value" :error="movements.error.value"
          :empty="!movements.items.value.length" @retry="movements.refresh"
        >
          <template #empty>
            <Boxes :size="30" />
            <p>还没有出入库流水</p>
            <small>收货、调拨与销售出库后显示在这里</small>
            <RouterLink class="btn btn-small" to="/warehouse/purchases">查看采购单</RouterLink>
          </template>
          <div class="recent">
            <RouterLink
              v-for="row in movements.items.value" :key="row.id"
              :to="{path:'/warehouse/movements',query:{id:row.id}}"
            >
              <span class="sign" :class="{out:row.delta_milli<0}">
                <ArrowUpRight v-if="row.delta_milli<0" :size="16"/>
                <ArrowDownLeft v-else :size="16"/>
              </span>
              <span class="truncate">{{ row.name }}</span>
              <span class="subtle body-small">{{ movementLabel(row.kind) }}</span>
              <b class="num">{{ quantitySign(row.delta_milli) }}</b>
              <span class="subtle body-small num" :title="stamp(row.created_at)">{{ timeOf(row.created_at) }}</span>
            </RouterLink>
          </div>
        </AsyncState>
      </article>
    </div>
  </main>
</template>

<style scoped>
.two-col { display: grid; grid-template-columns: minmax(0,1.18fr) minmax(0,1fr); gap: var(--gap) }
.total {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  min-width: 0;
  padding: 25px 28px 23px;
  border-radius: var(--radius);
  background: #124a59;
  color: white;
  display: flex;
  justify-content: space-between;
  flex-direction: column;
  gap: 24px;
}
.warehouse {
  position: absolute;
  z-index: -1;
  width: min(56%,340px);
  right: -1%;
  top: 0;
  opacity: .65;
  mask-image: linear-gradient(125deg, transparent 8%,black 52%);
}
.total strong, .total b { color: white }
.total span { font-size: 13px; color: #bce1e3 }
.stock-head strong {
  font: var(--medium) clamp(28px,2.7vw,44px)/1.28 var(--font-number);
  display: block;
  margin-top: 6px;
  letter-spacing: -.02em;
  text-shadow: 0 1px 5px #124a59;
}
.stock-status {
  display: grid;
  grid-template-columns: repeat(3,1fr);
  padding-top: 16px;
  border-top: 1px solid #60929d77;
}
.stock-status b { display: block; font: var(--medium) 23px var(--font-number); margin-top: 4px }
.stock-status a:hover b { color: #a1f0ed }
.queue { display: grid; grid-template-columns: 1fr 1fr; padding: 0 var(--space) 15px; gap: 10px }
.queue a {
  display: flex;
  align-items: center;
  min-height: 63px;
  padding: 10px 12px;
  background: var(--light);
  gap: 9px;
  border-radius: 7px;
  color: var(--text);
}
.queue a:hover { background: var(--mist); color: var(--port) }
.queue a > :first-child { color: var(--sea) }
.queue a > :last-child { color: var(--muted) }
.queue .num { font-size: 12px; color: var(--quiet) }
.queue b { color: var(--ink); margin-right: 4px; font: var(--medium) 21px var(--font-number) }
.locate { display: flex; align-items: center; gap: 12px; padding: 14px var(--space) }
.locate label {
  flex: 1;
  display: flex;
  gap: 10px;
  align-items: center;
  color: var(--port);
  min-width: 0;
}
.locate input:enabled {
  padding: 5px 0;
  flex: 1;
  border: 0;
  box-shadow: none;
  outline: 0;
}
.locate label:focus-within { box-shadow: 0 1px 0 var(--sea) }
.separator { height: 24px; border-left: 1px solid var(--line); margin-inline: 8px }
.dist .dist-head, .dist a {
  display: grid;
  align-items: center;
  gap: 10px;
  grid-template-columns: 68px minmax(0,1fr) 122px 54px;
}
.dist a { min-height: 40px }
.dist a:hover { color: var(--port); background: var(--light) }
.dist-head { color: var(--quiet); font-size: 12px; margin-bottom: 6px }
.bar { height: 9px; border-radius: 2px; background: #eef4f5; overflow: hidden }
.bar i { display: block; height: 100%; background: #4e9e9b; border-radius: 2px }
.dist a:first-of-type .bar i { background: #116b71 }
.dist a:nth-of-type(2) .bar i { background: #278586 }
.recent { padding: 0 var(--space) var(--space) }
.recent a { display: grid; gap: 10px; grid-template-columns: 26px 1fr 70px 70px 42px; align-items: center; padding-block: 8px }
.recent a + a { border-top: 1px solid var(--rule) }
.recent a:hover { color: var(--sea) }
.sign { display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; background: var(--foam); color: var(--sea) }
.sign.out { color: var(--blue); background: var(--sky) }
.empty-state { min-height: 240px }
@media(max-width:1240px) {
  .two-col { grid-template-columns: repeat(2,minmax(0,1fr)) }
  .queue { gap: 8px }
  .queue a { padding: 9px; gap: 6px; font-size: 13px }
  .queue a > :last-child { display: none }
  .recent a { grid-template-columns: 26px 1fr 64px 55px 37px; gap: 7px }
  .locate { gap: 7px }
}
@media(max-width:1050px) {
  .two-col { grid-template-columns: 1fr }
  .queue { grid-template-columns: repeat(4,minmax(0,1fr)) }
  .total { gap: 15px }
  .dist .dist-head, .dist a { grid-template-columns: 78px 1fr 112px 55px }
  .separator { display: none }
}
@media(max-width:830px) {
  .queue { grid-template-columns: 1fr 1fr }
  .locate { flex-wrap: wrap }
  .locate label { flex-basis: calc(100% - 120px) }
  .locate a { flex: 1; padding-inline: 5px }
}
@media(max-width:540px) {
  .two-col { grid-template-columns: minmax(0,1fr) }
  .total { padding: 18px; gap: 20px }
  .warehouse { opacity: .42 }
  .stock-status b { font-size: 19px }
  .queue a { min-height: 54px }
  .queue .lucide { display: none }
  .dist .dist-head,.dist a { grid-template-columns: 62px 1fr 96px 45px; gap: 7px; font-size: 13px }
  .dist-head span:nth-child(2) { visibility: hidden; white-space: nowrap }
  .locate a { font-size: 13px }
  .recent a { grid-template-columns: 24px 1fr 62px 55px }
  .recent a > :last-child { display: none }
}
</style>
