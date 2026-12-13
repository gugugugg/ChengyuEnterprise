<script setup lang="ts">
import { computed, ref } from 'vue'
import { LayoutGrid, List, Printer, RefreshCw } from 'lucide-vue-next'
import { depot, depotId } from '@/core/station'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { qty, ratio } from '@/core/format'
import { printSheets } from '@/core/paper'
import { entries } from '@/core/labels'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Download from '@/shared/Download.vue'
import type { ColumnSpec } from '@/core/export'
import { depotQuery } from './stock'
import { type BinInfo, temperatures, temperature } from './quality'
import BinCard from './BinCard.vue'

const {read} = useJump()
const selected = ref(read('code'))
const empty = ref(false)
const temp = ref('')
const gallery = ref(true)
const feed = useList<BinInfo>('bins', () => ({
  ...depotQuery(),empty: empty.value || undefined, temperature: temp.value,
}), {size:96})
const columns: ColumnSpec<BinInfo>[] = [
  ['仓库',b=>b.warehouse_id],
  ['货位',b=>b.code],
  ['库区',b=>b.section],
  ['温层',b=>temperature(b.temperature)],
  ['可拣选',b=>b.picking?'是':'否'],
  ['开放',b=>b.status==='open'?'是':'否'],
  ['品种',b=>b.products],
  ['已用',b=>b.used_milli/1000],
  ['容量',b=>b.max_milli/1000],
]
const rowsByAisle = computed(() => {
  const groups = new Map<string,BinInfo[]>()
  for (const row of feed.items.value) {
    const aisle = row.code.split('-')[0]
    const slots = groups.get(aisle) || []
    slots.push(row)
    groups.set(aisle,slots)
  }
  return Array.from(groups.entries())
})
function state(bin:BinInfo) {
  if (bin.status !== 'open') return 'closed'
  if (!bin.used_milli) return 'free'
  if (bin.used_milli >= bin.max_milli) return 'full'
  if (bin.used_milli > bin.max_milli * .8) return 'near'
  return 'occupied'
}

function paper() {
  printSheets({
    title:depot.value.name+' · 货位巡查表',
    meta:['第 '+feed.page.value+' 页　　巡查日期　　　　　　　　　巡查人'],
    columns:['库区','货位','温层','品种','占用','容量','状态','巡查结果'],
    rows:feed.items.value.map(r=>[
      r.section,r.code,temperature(r.temperature),r.products,qty(r.used_milli),qty(r.max_milli),
      r.status==='open'?'开放':'关闭','',
    ]),
  })
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>货位管理</h1><p>{{ depot.name }}　·　容量、温层与拣选位</p></div>
      <div class="actions">
        <Download path="bins" :query="feed.params.value" :columns="columns" :file="'货位_'+depotId"/>
        <button class="btn-primary" :disabled="!feed.total.value" @click="paper"><Printer :size="16"/>打印本页巡查表</button>
      </div>
    </header>
    <section class="surface">
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="货位编码或库区" @submit="feed.find"/>
        <select v-model="temp" aria-label="温层">
          <option value="">全部温层</option>
          <option v-for="item in entries(temperatures)" :key="item.key" :value="item.key">{{ item.label }}</option>
        </select>
        <label class="option"><input v-model="empty" type="checkbox">仅空货位</label>
        <div class="segments push">
          <button :aria-pressed="gallery" @click="gallery=true"><LayoutGrid :size="15"/>货位图</button>
          <button :aria-pressed="!gallery" @click="gallery=false"><List :size="16"/>清册</button>
        </div>
        <button class="btn-icon" @click="feed.refresh" aria-label="刷新"><RefreshCw :size="16"/></button>
      </div>
      <div class="keys" v-if="gallery">
        <span><i class="free"/>空位</span>
        <span><i class="occupied"/>有货</span>
        <span><i class="near"/>超过八成</span>
        <span><i class="full"/>满位</span>
        <span><i class="closed"/>关闭</span>
      </div>
      <RecordSet :source="feed" v-slot="{items}">
        <div v-if="gallery" class="shelves">
          <div v-for="[aisle,group] in rowsByAisle" :key="aisle" class="aisle">
            <div class="lane">
              <b>{{ aisle }}</b><small>{{ group[0].section }}</small>
            </div>
            <div class="slots">
              <button
                v-for="b in group" :key="b.code"
                :class="state(b)"
                :title="b.section+' · '+temperature(b.temperature)+'　已用 '+qty(b.used_milli)+' / '+qty(b.max_milli)"
                @click="selected=b.code"
              >
                <b>{{ b.code }}</b><small>{{ b.status!=='open'?'已关闭':b.used_milli?qty(b.used_milli):'空位' }}</small>
              </button>
            </div>
          </div>
        </div>
        <table v-else class="grid-table">
          <thead>
            <tr><th>货位</th><th>库区</th><th>温层</th><th>用途</th><th>状态</th>
              <th class="num">品种</th><th class="num">已用</th><th class="num">容量</th><th class="num">占用率</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="b in items" :key="b.code" class="clickable" @click="selected=b.code">
              <td class="mono">{{ b.code }}</td>
              <td class="nowrap">{{ b.section }}</td>
              <td class="nowrap">{{ temperature(b.temperature) }}</td>
              <td class="nowrap">{{ b.picking?'拣选':'存储' }}</td>
              <td class="nowrap">{{ b.status==='open'?'开放':'关闭' }}</td>
              <td class="num">{{ b.products }}</td>
              <td class="num">{{ qty(b.used_milli) }}</td>
              <td class="num">{{ qty(b.max_milli) }}</td>
              <td class="num">{{ ratio(b.used_milli,b.max_milli) }}%</td>
              <td><button class="btn-link">查看</button></td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <BinCard v-if="selected" :code="selected" @close="selected=''" @changed="feed.refresh"/>
  </main>
</template>

<style scoped>
.keys {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 19px;
  padding: 0 var(--space) 14px;
  color: var(--quiet);
  font-size: 13px;
  border-bottom: 1px solid var(--rule);
}
.keys span { display: inline-flex; align-items: center; gap: 6px }
.keys i { width: 13px; height: 13px; border-radius: 3px }
.free { background: var(--light); border: 1px dashed #ccd9df; color: var(--quiet) }
.occupied { background: #d9f1ec; border: 1px solid #afded9; color: #13605b }
.near { background: #ffecd7; border: 1px solid #f5ceaa; color: #914713 }
.full { background: #fce5e2; border: 1px solid #f4c3be; color: var(--danger) }
.closed { background: repeating-linear-gradient(135deg,#e9eff1 0 2px, #f9fbfb 2px 6px); border: 1px solid #dce6ec; color: var(--muted) }
.shelves { padding: 14px var(--space); min-width: 760px }
.aisle { display: grid; grid-template-columns: 89px 1fr; align-items: center; padding-block: 5px }
.aisle:nth-child(even):not(:last-child) { margin-bottom: 9px; padding-bottom: 14px; border-bottom: 1px solid var(--rule) }
.lane b { display: block; font-family: var(--font-ref) }
.lane small { color: var(--quiet) }
.slots { display: grid; grid-template-columns: repeat(8,minmax(0,1fr)); gap: 10px }
.slots button { border-radius: 6px; padding: 6px 3px; display: grid; gap: 2px; min-width: 0 }
.slots button:hover { box-shadow: inset 0 0 0 1px var(--sea) }
.slots b { color: inherit; font-family: var(--font-ref); font-size: 13px }
.slots small { font-size: 12px; font-variant-numeric: tabular-nums }
@media (max-width:740px) {
  .shelves { min-width: 0 }
  .slots { grid-template-columns: repeat(4,minmax(0,1fr)); gap: 6px }
  .aisle { grid-template-columns: 1fr; gap: 7px }
  .lane { display: flex; gap: 7px }
}
</style>
