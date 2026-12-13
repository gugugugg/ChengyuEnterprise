<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Download,CalendarDays } from 'lucide-vue-next'
import { numeric,money,fromMinor,qty,shortDate,ratio } from '@/core/format'
import { depotId,depotCurrency,today } from '@/core/station'
import { saveSheet } from '@/core/export'
import { useJump } from '@/core/params'
import { useRead } from '@/core/lists'
import { useRows,contains } from '@/core/slice'
import { type Lot,depotQuery } from '../stock/stock'
import { condition,qualityTerms } from '../stock/quality'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import Pager from '@/shared/Pager.vue'

interface Band {
  name:string
  batches:number
  value:number
  qty_milli:number
}
interface BandGroup extends Band {
  urgent?:number
  [label:string]:number|string|undefined
}
interface LotRow extends Lot {
  days:number|null
  category:string
  band:string
  value:number
}
const {read}=useJump()
const date=ref(today.value)
const group=ref('category')
const due=ref(read('due','30'))
const bands=ref('3,7,15,30,60,90')
const {data,error,loading,refresh}=useRead<{groups:BandGroup[];bands:Band[];value:number}>('reports/inventory/expiry',()=>({
  ...depotQuery(),group:group.value,as_of:date.value,due:due.value,bands:bands.value,
}),()=>Boolean(date.value))
const fields:Record<string,string>={category:'商品部门',sku:'商品',supplier_id:'供应商',status:'质量状态',bin:'货位',batch:'批号'}
const options:Record<string,string>={
  '1,2,3,5,7,14':'生鲜 · 1 天预警','3,7,15,30,60,90':'常规 · 3 天预警','15,30,60,90,180,365':'长效 · 15 天预警',
}
const sort=ref('urgent')
const q=ref('')
const label=(r:BandGroup)=>group.value==='status'?condition(r.name):r.name
const rows=computed(()=>(data.value?.groups||[]).filter(r=>contains(q.value,label(r)))
  .sort((a,b)=>Number(b[sort.value]||0)-Number(a[sort.value]||0)))
const {portion,count,page,size}=useRows(rows)
const drill=ref<{name?:string;band?:string;title:string}>()
const detail=useRead<{rows:LotRow[]}>('reports/inventory/expiry',()=>({
  ...depotQuery(),as_of:date.value,due:due.value,bands:bands.value,detail:1,
  [group.value==='supplier_id'?'supplier':group.value]:drill.value?.name,
  band:drill.value?.band,
}),()=>Boolean(drill.value))
const {portion:lots,count:n,page:lotPage,size:lotSize}=useRows(()=>detail.data.value?.rows||[])
watch(rows,()=>page.value=1)
watch(drill,()=>lotPage.value=1)
function inspect(r?:BandGroup,band?:string) {
  drill.value={name:r?.name,band,title:[r?label(r):'全部商品',band].filter(Boolean).join(' · ')}
}
const cost=(n:number)=>money(n,depotCurrency.value)
const amount=(n:number)=>fromMinor(n,depotCurrency.value)
function exportRows() {
  const keys=(data.value?.bands||[]).map(b=>b.name)
  saveSheet('效期_'+depotId.value+'_'+date.value,[fields[group.value],'批次数','数量','本位币','库存成本','预警金额',...keys],
    rows.value.map(r=>[label(r),r.batches,r.qty_milli/1000,depotCurrency.value,amount(r.value),amount(r.urgent||0),...keys.map(k=>amount(Number(r[k]||0)))])
  )
}
function exportDetail() {
  saveSheet('效期批次_'+depotId.value+'_'+date.value,['批次单号','货号','品名','批号','货位','质量状态','到期日','剩余天数','效期范围','数量','单位','本位币','库存成本','入库单'],
    (detail.data.value?.rows||[]).map(r=>[r.id,r.sku,r.name,r.batch,r.bin,condition(r.status),r.expires,r.days,r.band,r.qty_milli/1000,r.unit,depotCurrency.value,amount(r.value),r.receipt])
  )
}
</script>

<template>
  <div class="tools">
    <label class="field-inline"><CalendarDays :size="16"/>截至<input type="date" v-model="date" aria-label="效期基准日"></label>
    <select v-model="due" aria-label="离到期"><option value="">全部效期</option><option value="0">今日及已到期</option>
      <option v-for="d in [3,7,15,30,60,90,180,365]" :key="d" :value="String(d)">{{ d }} 天内到期</option>
    </select>
    <select v-model="bands" aria-label="预警标准"><option v-for="(v,k) in options" :key="k" :value="k">{{ v }}</option></select>
    <select v-model="group" aria-label="效期分组"><option v-for="(v,k) in fields" :key="k" :value="k">{{ v }}</option></select>
    <span class="grow"/><button class="btn" :disabled="!count" @click="exportRows"><Download :size="16"/>导出效期表</button>
  </div>
  <AsyncState :loading="loading" :error="error" :empty="!data?.groups.length" label="当前范围没有到期批次" @retry="refresh">
    <template v-if="data">
      <div class="bands">
        <button v-for="r in data.bands" :key="r.name" @click="inspect(undefined,r.name)">
          <span>{{ r.name }}　{{ numeric(r.batches) }} 批</span>
          <strong>{{ cost(r.value) }}</strong>
          <i><b :style="{width:ratio(r.value,data.value)+'%'}"/></i>
        </button>
      </div>
      <div class="tools">
        <SearchInput v-model="q" :placeholder="'查找'+fields[group]"/>
        <select v-model="sort" aria-label="效期排序">
          <option value="urgent">按预警金额</option><option value="value">按库存金额</option><option value="batches">按批次数</option>
        </select>
        <span class="grow"/><span>库存成本合计　<strong>{{ cost(data.value) }}</strong></span>
        <button class="btn-link" @click="inspect()">全部批次</button>
      </div>
      <div class="grid-wrap"><table class="grid-table">
        <thead><tr>
          <th>{{ fields[group] }}</th><th class="num">批次数</th><th class="num">库存成本</th><th class="num">预警金额</th>
          <th class="num" v-for="b in data.bands" :key="b.name">{{ b.name }}</th>
        </tr></thead>
        <tbody><tr v-for="r in portion" :key="r.name">
          <td><button class="btn-link" @click="inspect(r)">{{ label(r) }}</button></td>
          <td class="num">{{ numeric(r.batches) }}</td><td class="num weight">{{ cost(r.value) }}</td>
          <td class="num" :class="{warning:r.urgent}">{{ cost(r.urgent||0) }}</td>
          <td class="num" v-for="b in data.bands" :key="b.name">
            <button class="btn-link" v-if="r[b.name]!=null" @click="inspect(r,b.name)">{{ cost(Number(r[b.name])) }}</button>
            <span class="subtle" v-else>—</span>
          </td>
        </tr></tbody>
      </table></div>
      <Pager v-model="page" v-model:size="size" :total="count"/>
    </template>
  </AsyncState>
  <Modal v-if="drill" :title="drill.title" :subtitle="'批次效期 · '+date+' · '+depotCurrency" size="xl" @close="drill=undefined">
    <template #extra><button class="btn" :disabled="!n" @click="exportDetail"><Download :size="15"/>导出批次</button></template>
    <AsyncState :error="detail.error.value" :loading="detail.loading.value" :empty="!n" @retry="detail.refresh">
      <div class="grid-wrap line"><table class="grid-table">
        <thead><tr><th>商品</th><th>批号 / 货位</th><th>质量</th><th>到期日</th><th class="num">余天</th><th class="num">数量</th><th class="num">成本</th></tr></thead>
        <tbody><tr v-for="r in lots" :key="r.id">
          <td><RouterLink class="btn-link" :to="{path:'/hq/inventory',query:{detail:r.sku}}">{{ r.name }}</RouterLink><span class="aux mono">{{ r.sku }}</span></td>
          <td>{{ r.batch }}<span class="aux">{{ r.bin }}</span></td>
          <td><StateTag :value="r.status" :terms="qualityTerms"/></td><td>{{ shortDate(r.expires) }}</td>
          <td class="num" :class="{warning:r.days!=null&&r.days<=Number(bands.split(',')[0])}">{{ numeric(r.days) }}</td>
          <td class="num">{{ qty(r.qty_milli) }} {{ r.unit }}</td><td class="num">{{ cost(r.value) }}</td>
        </tr></tbody>
      </table></div>
      <Pager v-model="lotPage" v-model:size="lotSize" :total="n"/>
    </AsyncState>
  </Modal>
</template>

<style scoped>
.bands { display:flex; padding:17px var(--space); gap:18px; background:var(--mist); overflow-x:auto }
.bands button { flex:1; text-align:left; min-width:136px; display:grid; gap:8px; color:var(--quiet); font-size:13px }
.bands strong { font:600 21px var(--font-number) }
.bands button:hover strong { color:var(--sea) }
.bands i { display:block; background:var(--rule); height:5px; border-radius:4px; overflow:hidden }
.bands b { display:block; height:100%; background:var(--sea); border-radius:4px }
.bands button:first-child b { background:#c67935 }
</style>
