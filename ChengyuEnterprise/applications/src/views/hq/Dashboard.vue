<script setup lang="ts">
import { computed,ref } from 'vue'
import {
  ArrowUpRight,ChartNoAxesCombined,Coins,Download,ReceiptText,ShoppingBag,TrendingUp,RefreshCw,MapPin,
} from 'lucide-vue-next'
import { today,stores,chooseShop } from '@/core/station'
import { useRead } from '@/core/lists'
import { money,shiftDays,numeric,percent,ratio } from '@/core/format'
import {
  indicators,comparisons,summaryKeys,rate,changeText,reportNumber,branchExport,
  type Network,type Metric,type Branch,
} from '@/core/reports'
import { useJump } from '@/core/params'
import { useAction } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import DateRange from '@/shared/DateRange.vue'
import TrendChart from '@/shared/TrendChart.vue'
import Hours from './Hours.vue'
import NetworkPanel from './NetworkPanel.vue'
import StoreSales from './StoreSales.vue'

const {read,move}=useJump()
const from=ref(read('from',shiftDays(today.value,-29)))
const to=ref(read('to',today.value))
const group=ref('day')
const region=ref('')
const comparison=ref('previous')
const mode=ref('daily')
const selected=ref<Metric>('net')
const ranking=ref(false)
const branch=ref<Branch>()
const geography:Record<string,string>={CN:'华东',JP:'关西',US:'北美西部'}
const periods:Record<string,string>={day:'日',week:'周',month:'月'}
const icons={net:ShoppingBag,tickets:ReceiptText,average:Coins,margin:TrendingUp} as Record<Metric,typeof ShoppingBag>
const filter=computed(()=>({
  from:from.value,to:to.value,comparison:comparison.value,group:group.value,region:region.value,mode:mode.value,
}))
const {data,error,loading,refresh}=useRead<Network>('reports/network',filter,()=>!!from.value&&!!to.value&&from.value<=to.value)
const lastActive=computed(()=>{
  const report=data.value
  if(!report||report.group!=='day'||report.to!==today.value||report.trend.at(-1)?.active) return
  return [...report.trend].reverse().find(p=>p.active)?.date
})
const series=computed(()=>data.value?.trend.map(p=>({label:p.date,value:p[selected.value]}))||[])
const prior=computed(()=>data.value?.previous_trend.map(p=>({label:p.date,value:p[selected.value]}))||[])
const cards=computed(()=>summaryKeys.map(key=>({
  key,name:indicators[key],value:reportNumber(data.value?.totals[key]??null,key),
  diff:key==='net'?data.value?.totals.growth_bp??null:rate(data.value?.totals[key]??null,data.value?.previous[key]??null),
})))
const rankingBase=computed(()=>Math.max(1,...(data.value?.rows||[]).map(r=>r.cny_net)))
const branchTitle=(r:Branch)=>r.name.split('·').at(-1)?.trim()
const {perform,working}=useAction()
const hourVersion=ref(0)
function reload() {
  hourVersion.value++
  refresh()
}
function inspect(row:Branch) {
  ranking.value=false
  branch.value=row
}
function analyse(row:Branch) {
  perform(async()=>{
    await chooseShop(row.store_id)
    await move('/hq/sales',{from:from.value,to:to.value})
  })
}
</script>

<template>
  <main class="work-page dashboard">
    <header class="page-heading">
      <div><h1>经营总览</h1><p>集团经营中心　/　{{ geography[region]||'全部区域' }}　·　按人民币汇总</p></div>
      <div class="actions">
        <select v-model="region" aria-label="经营区域"><option value="">全部区域</option>
          <option v-for="(label,k) in geography" :key="k" :value="k">{{ label }}</option>
        </select>
        <select aria-label="折算基准" v-model="mode"><option value="daily">逐日汇率</option><option value="closing">期末汇率</option></select>
        <button class="btn" :disabled="loading" @click="reload"><RefreshCw :size="15"/>刷新</button>
        <button class="btn-primary" :disabled="!data" @click="branchExport(data!)"><Download :size="16"/>导出排行</button>
      </div>
    </header>
    <div class="row-between wrap">
      <DateRange v-model:from="from" v-model:to="to" presets/>
      <label class="field-inline">对比
        <select v-model="comparison" aria-label="比较周期">
          <option v-for="(label,k) in comparisons" :key="k" :value="k">{{ label }}</option>
        </select>
      </label>
    </div>
    <AsyncState :loading="loading&&!data" :error="error" :empty="!data" label="请选择一个完整日期范围" @retry="refresh">
      <template v-if="data">
        <div class="metrics">
          <button v-for="card in cards" :key="card.key" class="surface metric" :class="{active:selected===card.key}"
            :aria-pressed="selected===card.key" @click="selected=card.key">
            <div class="row-between">
              <span>{{ card.name }}<small>（{{ card.key==='tickets'?'笔':'元' }}）</small></span>
              <component :is="icons[card.key]" :size="18"/>
            </div>
            <strong>{{ card.value }}</strong>
            <div class="row-between">
              <small>较{{ comparisons[comparison] }}
                <b :class="card.diff==null?'':card.diff>=0?'success':'warning'">{{ changeText(card.diff) }}</b>
              </small>
              <small v-if="card.key==='margin'">毛利率 {{ percent(data.totals.margin_bp) }}</small>
            </div>
          </button>
        </div>
        <div class="board-columns">
          <section class="surface movement">
            <div class="row-between wrap">
              <h2 class="row-tight"><ChartNoAxesCombined :size="19"/>{{ indicators[selected] }}趋势</h2>
              <div class="segments">
                <button v-for="(label,k) in periods" :key="k" @click="group=k" :aria-pressed="group===k">按{{ label }}</button>
              </div>
            </div>
            <div class="legend">
              <span><i/>本期</span>
              <span><i class="prior"/>{{ comparisons[comparison] }}　{{ data.comparison.from }} — {{ data.comparison.to }}</span>
              <span v-if="lastActive">最近交易日　{{ lastActive }}</span>
            </div>
            <TrendChart :series="series" :previous="prior" :comparison="comparisons[comparison]" :label="indicators[selected]" :metric="selected"/>
          </section>
          <section class="surface ranking">
            <div class="row-between">
              <h2>门店销售排行</h2>
              <button class="btn-link" @click="ranking=true">全部 {{ data.rows.length }} 家 <ArrowUpRight :size="15"/></button>
            </div>
            <div class="guide"><span>门店</span><span>净销售额</span><span>增长</span></div>
            <button v-for="(r,i) in data.rows.slice(0,6)" :key="r.store_id" class="rank" @click="inspect(r)">
              <span class="row-tight"><i :class="{top:i<3}">{{ String(r.rank).padStart(2,'0') }}</i>{{ branchTitle(r) }}</span>
              <span class="amount">{{ money(r.cny_net) }}<b :style="{width:Math.max(0,ratio(r.cny_net,rankingBase))+'%'}"/></span>
              <span :class="r.growth_bp==null?'subtle':r.growth_bp>=0?'success':'warning'">{{ changeText(r.growth_bp) }}</span>
            </button>
          </section>
        </div>
        <div class="board-columns bottom">
          <Hours :from="from" :to="to" :region="region" :key="hourVersion"/>
          <section class="surface regions">
            <h2>区域构成</h2>
            <div class="market-count"><MapPin :size="16"/>
              本期 {{ data.totals.active }} / {{ data.rows.length }} 家门店有交易
            </div>
            <div class="share-strip">
              <span v-for="r in data.regions" :key="r.region" :class="r.region" :style="{width:Math.max(0,(r.share_bp||0)/100)+'%'}"/>
            </div>
            <button class="territory" v-for="r in data.regions" :key="r.region" @click="region=region?'':r.region">
              <span><i :class="r.region"/>{{ r.name }}
                <small>{{ stores.filter(s=>s.region===r.region).length }} 家</small></span>
              <strong>{{ money(r.net) }}</strong>
              <span>{{ percent(r.share_bp) }}</span>
            </button>
            <div class="row-between foot"><span>会员交易 {{ numeric(data.totals.members) }} 笔</span><span>退款率 {{ percent(data.totals.return_bp) }}</span></div>
          </section>
        </div>
        <NetworkPanel v-if="ranking" :network="data" :region="region" @open="inspect" @close="ranking=false"/>
        <StoreSales v-if="branch" :branch="branch" :network="data" :working="working" @analyse="analyse(branch!)" @close="branch=undefined"/>
      </template>
    </AsyncState>
  </main>
</template>

<style scoped>
.dashboard { gap:18px }
.metrics { display:grid; gap:16px; grid-template-columns:repeat(4,minmax(0,1fr)) }
.metric { padding:17px 21px; text-align:left; background:white; color:var(--text); transition:border .15s,background .15s }
.metric:hover { border-color:var(--sea) }
.metric svg { color:var(--sea) }
.metric small { font-size:12px; color:var(--quiet); white-space:nowrap }
.metric b { margin-left:4px; font-weight:var(--medium) }
.metric strong { display:block; font:600 clamp(25px,2.1vw,36px)/1.2 var(--font-number); letter-spacing:-.03em; margin:10px 0 }
.metric.active { border-color:var(--dock); color:#f5fffd; background:var(--dock) }
.metric.active strong { color:white }
.metric.active small { color:#c6d9dd }
.metric.active svg,.metric.active .success { color:#94e1cb }
.metric.active .warning { color:#ffd1a9 }
.board-columns { display:grid; gap:16px; grid-template-columns:minmax(0,1.85fr) minmax(362px,1fr) }
.movement,.ranking,.regions { padding:20px var(--space) }
.movement h2 svg { color:var(--sea) }
.legend { display:flex; flex-wrap:wrap; gap:5px 18px; margin:14px 0 10px; font-size:12px; color:var(--quiet) }
.legend span { display:flex; align-items:center; gap:6px }
.legend i { width:19px; border-top:3px solid #0b837c }
.legend i.prior { border-top:2px dashed #9babba }
.ranking { display:flex; flex-direction:column }
.guide,.rank,.territory { display:grid; align-items:center; grid-template-columns:1.1fr 1fr .75fr; gap:8px; width:100%; text-align:right }
.guide span:first-child,.rank>span:first-child,.territory span:first-child { text-align:left }
.guide { margin:20px 0 4px; font-size:12px; color:var(--quiet) }
.rank { min-height:44px; flex-grow:1; font-size:13px }
.rank:hover,.territory:hover { color:var(--sea); background:var(--mist) }
.rank i { color:var(--muted); font:550 14px var(--font-number) }
.rank i.top { color:var(--sea) }
.rank .amount { font:550 14px var(--font-number); position:relative; padding-top:2px }
.amount b { position:absolute; right:0; bottom:-6px; background:var(--glass); border-radius:3px; height:3px }
.market-count,.foot { font-size:13px; color:var(--quiet) }
.market-count { display:flex; align-items:center; gap:6px; margin-top:6px }
.share-strip { display:flex; height:11px; margin:22px 0 13px; gap:2px; overflow:hidden; border-radius:5px; background:var(--light) }
.CN { background:#0a807b }
.JP { background:#cb8649 }
.US { background:#5978a1 }
.territory { min-height:43px; font-size:13px }
.territory strong { font:550 15px var(--font-number) }
.territory small { margin-left:6px; color:var(--quiet) }
.territory i { display:inline-block; width:8px; height:8px; border-radius:2px; margin-right:8px }
.foot { border-top:1px solid var(--rule); padding-top:14px; margin-top:16px }
@media(max-width:1240px){
  .metrics { gap:10px }
  .metric { padding:14px }
  .metric small { font-size:11px }
  .board-columns { grid-template-columns:minmax(0,1.6fr) minmax(320px,1fr) }
  .guide,.rank,.territory { gap:4px }
}
@media(max-width:1050px){
  .board-columns { grid-template-columns:1fr }
  .metrics { grid-template-columns:repeat(2,minmax(0,1fr)) }
  .rank { border-bottom:1px solid var(--rule) }
}
@media(max-width:560px){
  .metric { padding:12px }
  .metric strong { font-size:clamp(19px,5.2vw,25px) }
  .metric .row-between { flex-wrap:wrap; gap:4px }
  .metric svg,.metric .row-between small+small { display:none }
  .metric .row-between>span { font-size:13px }
  .dashboard { gap:12px }
}
</style>
