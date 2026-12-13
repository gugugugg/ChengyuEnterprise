<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { Plus,RefreshCw } from 'lucide-vue-next'
import { useRead,useList } from '@/core/lists'
import { current,issue } from '@/core/district'
import { useAction,notify } from '@/core/notices'
import { useJump } from '@/core/params'
import { currency,today,shop,storeShort } from '@/core/station'
import { money,percent,numeric,qty,previousMonth } from '@/core/format'
import { actions,sorting,criteria,type Table,type Portfolio,type Appraisal,type Review } from '@/core/merchandise'
import type { Dimensions } from '@/core/reports'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import ItemReport from './ItemReport.vue'
import RangeLog from './RangeLog.vue'
import Reviews from './Reviews.vue'

const jump=useJump()
const tabs={list:'单品评估',mix:'品类组合',matrix:'贡献与波动',reviews:'月评办理',range:'门店进退市'}
const tab=ref(jump.read('view','list'))
const month=ref(jump.read('month',previousMonth(today.value)))
const within=ref('category')
const group=ref('category')
const category=ref('')
const selected=ref<string[]>([])
const focus=shallowRef<Appraisal>()
const grade=ref('')
const suggestion=ref('')
const contribution=ref('margin')
const sort=ref('score')
const order=ref('desc')
const view=ref('sales')
const choose=ref(false)
const drafts=ref(jump.read('id'))
const heading=ref('')
const effective=ref(today.value)
const top=ref(12)
const query=ref('')
const choice=ref('')
const active=ref(true)
const {perform,working,reason}=useAction()
const fields={category:'品类',supplier:'供应商',brand:'品牌',store:'全店'}
const grouping={category:'品类',brand:'品牌',supplier:'供应商',abc:'贡献等级',xyz:'销量波动',suggestion:'处理建议'}
const {data:dimensions}=useRead<Dimensions>('reports/dimensions',current())
const filters=computed(()=>({
  month:month.value,within:within.value,contribution:contribution.value,category:category.value,
  group:grade.value,suggestion:suggestion.value,sort:sort.value,order:order.value,include_inactive:!active.value,
}))
const listing=useList<Appraisal>('reports/range',current(filters),{enabled:()=>tab.value==='list'||tab.value==='matrix'})
const portfolio=useRead<Portfolio>('reports/range/portfolio',current(()=>({...filters.value,group_by:group.value})),()=>tab.value==='mix')
const report=computed(()=>listing.data.value as unknown as Table|undefined)
watch([month,category,within],()=>{selected.value=[]})
function reset(){
  listing.refresh()
  portfolio.refresh()
}
function narrow(type:string,recommendation=''){
  grade.value=type
  suggestion.value=recommendation
  tab.value='list'
}
function prepare(){
  heading.value=month.value+' '+(category.value||storeShort(shop.value))+'品类月评'
  query.value=listing.search.value
  choice.value=selected.value.length?'chosen':'top'
  reason.value=''
  choose.value=true
}
function review(){
  perform(async()=>{
    const scope=choice.value==='chosen'?{skus:selected.value,month:month.value,contribution:contribution.value,within:within.value}:
      {...filters.value,q:query.value,top:top.value}
    const result=await issue<Review>('range/reviews',{...scope,title:heading.value,effective:effective.value})
    notify('月评单已登记',result.id)
    choose.value=false
    selected.value=[]
    openReview(result.id)
  },true)
}
function openReview(id:string){
  drafts.value=id
  tab.value='reviews'
}
function value(n:number|null){return money(n,currency.value)}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>品类月评</h1><p>{{storeShort(shop)}}　/　品类经理 · 品种、毛利、货架与周转</p></div>
      <div class="actions">
        <button class="btn" @click="jump.move('/hq/baskets',{month})">关联购买</button>
        <template v-if="!['reviews','range'].includes(tab)">
          <button class="btn" @click="reset"><RefreshCw :size="16"/>重算</button>
          <button class="btn-primary" @click="prepare"><Plus :size="16"/>提请评审{{selected.length?' · '+selected.length:''}}</button>
        </template>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(text,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{text}}</button>
      </nav>
      <div v-if="!['reviews','range'].includes(tab)" class="tools">
        <label class="field-inline">观察月<input type="month" v-model="month"></label>
        <select aria-label="商品品类" v-model="category"><option value="">全部品类</option>
          <option v-for="d in dimensions?.departments" :key="d.code">{{d.name}}</option>
        </select>
        <label class="field-inline">排名范围<select v-model="within">
          <option v-for="(text,k) in fields" :key="k" :value="k">{{text}}</option>
        </select></label>
        <label class="field-inline">贡献依据<select v-model="contribution">
          <option v-for="(text,k) in criteria" :key="k" :value="k">{{text}}</option>
        </select></label>
        <label class="row-tight"><input type="checkbox" v-model="active">只看启用</label>
        <button v-if="grade||suggestion" class="btn-link" @click="narrow('')">清除评级筛选</button>
      </div>
      <dl v-if="report&&['list','matrix'].includes(tab)" class="paper-band dark">
        <div><dt>参评品种</dt><dd>{{numeric(report.totals.count)}}<span>共检索 {{numeric(report.scanned)}}</span></dd></div>
        <div><dt>有销品种</dt><dd>{{numeric(report.totals.sales_count)}}<span>{{percent(report.totals.coverage_bp)}}</span></dd></div>
        <div><dt>在架品种</dt><dd>{{numeric(report.totals.displayed)}}</dd></div>
        <div><dt>净销售 · {{currency}}</dt><dd>{{value(report.totals.net)}}</dd></div>
        <div><dt>毛利额</dt><dd>{{value(report.totals.margin)}}<span>{{percent(report.totals.profit_bp)}}</span></dd></div>
      </dl>
      <template v-if="tab==='list'">
        <div class="tools">
          <SearchInput v-model="listing.search.value" placeholder="货号、条码或品名" @submit="listing.find"/>
          <input v-model.trim.lazy="grade" aria-label="贡献与波动" size="7" placeholder="如 AY">
          <select v-model="suggestion" aria-label="建议">
            <option value="">全部建议</option>
            <option v-for="(text,k) in actions" :key="k" :value="k">{{text}}</option>
          </select>
          <select v-model="sort" aria-label="排序字段">
            <option v-for="(text,k) in sorting" :key="k" :value="k">{{text}}</option>
          </select>
          <select v-model="order" aria-label="顺序"><option value="desc">从高到低</option><option value="asc">从低到高</option></select>
          <button class="btn" @click="view=view==='sales'?'stock':'sales'">{{view==='sales'?'陈列与库存':'销售与毛利'}}</button>
          <button v-if="selected.length" class="btn-link" @click="selected=[]">清空已选</button>
        </div>
        <RecordSet :source="listing" label="没有符合评估条件的商品">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>选</th><th>商品</th><th>评级</th><th class="num">综合分</th>
                <template v-if="view==='sales'"><th class="num">销售量</th><th class="num">净销售</th><th class="num">毛利</th><th class="num">毛利率</th></template>
                <template v-else><th>位置</th><th class="num">排面</th><th class="num">可售量</th><th class="num">覆盖天数</th></template>
                <th>建议</th><th>当前状态</th>
              </tr></thead>
              <tbody><tr v-for="r in items" :key="r.sku">
                <td><input type="checkbox" :value="r.sku" v-model="selected" :aria-label="'参评 '+r.name"></td>
                <td><button class="btn-link" @click="focus=r">{{r.name}}</button><p class="subtle">{{r.sku}} · {{r.category}}</p></td>
                <td><b>{{r.group}}</b></td><td class="num">{{r.score}}</td>
                <template v-if="view==='sales'">
                  <td class="num">{{qty(r.quantity)}} {{r.unit}}</td><td class="num">{{value(r.net)}}</td>
                  <td class="num">{{value(r.margin)}}</td><td class="num">{{percent(r.margin_bp)}}</td>
                </template>
                <template v-else>
                  <td>{{r.positions.join('、')||'—'}}</td><td class="num">{{r.faces}} {{r.locked?'· 固定':''}}</td>
                  <td class="num">{{qty(r.available_milli)}}</td><td class="num">{{numeric(r.cover)}}</td>
                </template>
                <td>{{r.choice_name}}</td><td>{{r.active?'在售':'停售'}}</td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <template v-else-if="tab==='mix'">
        <div class="tools">
          <label class="field-inline">合并方式<select v-model="group">
            <option v-for="(text,k) in grouping" :key="k" :value="k">{{text}}</option>
          </select></label>
          <small class="subtle">按各组查看在本次评估范围中的商品与销售占比</small>
        </div>
        <AsyncState :loading="portfolio.loading.value" :error="portfolio.error.value" @retry="portfolio.refresh">
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>{{grouping[group as keyof typeof grouping]}}</th><th class="num">品种</th><th class="num">品种占比</th>
                <th class="num">有销品种</th><th class="num">净销售</th><th class="num">销售占比</th><th class="num">毛利</th>
                <th class="num">面均销售</th><th class="num">库存额</th></tr></thead>
              <tbody><tr v-for="r in portfolio.data.value?.rows" :key="r.key">
                <td><button v-if="group==='category'" class="btn-link" @click="category=r.key;tab='list'">{{r.key}}</button>
                  <span v-else>{{group==='suggestion'?actions[r.key]:r.key}}</span></td>
                <td class="num">{{numeric(r.count)}}</td><td class="num">{{percent(r.assortment_bp)}}</td>
                <td class="num">{{numeric(r.sales_count)}}</td><td class="num">{{value(r.net)}}</td>
                <td class="num">{{percent(r.sales_bp)}}</td><td class="num">{{value(r.margin)}}</td>
                <td class="num">{{value(r.sales_per_face)}}</td><td class="num">{{value(r.stock)}}</td>
              </tr></tbody>
            </table>
          </div>
        </AsyncState>
      </template>
      <AsyncState v-else-if="tab==='matrix'" :loading="listing.loading.value" :error="listing.error.value" @retry="listing.refresh">
        <div v-if="report" class="pad stack">
          <p class="subtle">按累计贡献划分 A、B、C。按周销量波动划分 X、Y、Z，周数不足记 U。</p>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>评级</th><th class="num">品种数</th><th class="num">在架</th><th class="num">排面数</th>
                <th class="num">净销售</th><th class="num">销售占比</th><th class="num">毛利率</th></tr></thead>
              <tbody><tr v-for="r in report.grid" :key="r.type">
                <td><button class="btn-link" @click="narrow(r.type)">{{r.type}}</button></td>
                <td class="num">{{numeric(r.count)}}</td><td class="num">{{numeric(r.displayed)}}</td><td class="num">{{numeric(r.faces)}}</td>
                <td class="num">{{value(r.net)}}</td><td class="num">{{percent(r.sales_bp)}}</td><td class="num">{{percent(r.profit_bp)}}</td>
              </tr></tbody>
            </table>
          </div>
          <div class="actions">
            <button v-for="r in report.actions" :key="r.action" class="btn" @click="narrow('',r.action)">{{r.title}} · {{numeric(r.count)}}</button>
          </div>
        </div>
      </AsyncState>
      <Reviews v-if="tab==='reviews'" :initial="drafts" @seen="drafts=''"/>
      <RangeLog v-if="tab==='range'" @detail="openReview"/>
    </div>
    <ItemReport v-if="focus&&report" :item="focus" :month :periods="report.periods" @close="focus=undefined"/>
    <Modal v-if="choose" title="提请品类评审" :subtitle="month+' · '+storeShort(shop)" :pending="working" :error="reason"
      submit="登记月评单" @submit="review" @close="choose=false">
      <div class="stack">
        <label class="field"><span>月评主题</span><input required v-model.trim="heading"></label>
        <label class="field"><span>意见生效日</span><input type="date" v-model="effective" required></label>
        <label class="field"><span>参评范围</span><select v-model="choice">
          <option value="top">按本次条件和排序取前若干项</option>
          <option value="chosen" v-if="selected.length">手选 {{selected.length}} 品</option>
        </select></label>
        <label class="field" v-if="choice==='top'"><span>上会品种数</span><input type="number" min="1" required v-model="top"></label>
        <p v-else class="subtle">{{selected.join('、')}}</p>
      </div>
    </Modal>
  </section>
</template>
