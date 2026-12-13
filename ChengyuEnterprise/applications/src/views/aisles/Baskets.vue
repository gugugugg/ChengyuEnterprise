<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { MapPinned } from 'lucide-vue-next'
import { current } from '@/core/district'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { currency,shop,storeShort,today } from '@/core/station'
import { money,percent,numeric,qty,previousMonth } from '@/core/format'
import { frequencies } from '@/core/aisles'
import { bases,pairOrder,type Pair,type Sample,type Article,type PairChange } from '@/core/merchandise'
import RecordSet from '@/shared/RecordSet.vue'
import SaleProof from './SaleProof.vue'
import Suggestions from './Suggestions.vue'
import Margin from './Margin.vue'

const jump=useJump()
const month=ref(jump.read('month',previousMonth(today.value)))
const tab=ref(jump.read('view','pairs'))
const menu={pairs:'联购组合',articles:'单品带购',change:'前后期变化',advice:'调架建议',margin:'毛利变动'}
const group=ref('sku')
const base=ref(jump.read('sku'))
const sort=ref('together')
const minimum=ref(2)
const top=ref(5)
const members=ref('')
const gifts=ref(false)
const deduct=ref(true)
const comparison=ref('month')
const proof=ref<{base:string;related?:string;title:string}>()
const order=ref('visits')
const articleOrders={visits:'购买次数',shared:'带购次数',alone:'单购次数',margin:'毛利',net:'销售',basket_average:'篮均金额',penetration_bp:'渗透率'}
const conditions=computed(()=>({
  month:month.value,group:group.value,only_members:members.value,gifts:gifts.value,deduct:deduct.value,
}))
const query=computed(()=>({...conditions.value,base:base.value,minimum:minimum.value}))
const pairs=useList<Pair>('reports/baskets',current(()=>({...query.value,top:top.value,sort:sort.value})),{
  enabled:()=>tab.value==='pairs',
})
const articles=useList<Article>('reports/baskets/articles',current(()=>({...conditions.value,order:order.value})),{
  enabled:()=>tab.value==='articles',
})
const changes=useList<PairChange>('reports/baskets/comparison',current(()=>({...query.value,comparison:comparison.value})),{
  enabled:()=>tab.value==='change',
})
const sample=computed(()=>(pairs.data.value as {sample?:Sample}|undefined)?.sample)
watch(group,()=>{base.value=''})
watch(tab,k=>{if(k==='advice')group.value='sku'})
function focus(code:string){
  base.value=code
  tab.value='pairs'
}
function show(v:number|null){
  return money(v,currency.value)
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>关联购买</h1><p>{{storeShort(shop)}}　/　小票、毛利与货架陈列</p></div>
      <div class="actions">
        <button class="btn" @click="jump.move('/hq/assortment',{month})">品类月评</button>
        <button class="btn-primary" @click="jump.move('/hq/aisles')"><MapPinned :size="16"/>陈列与巡架</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(name,k) in menu" :key="k" :aria-pressed="tab===k" @click="tab=k">{{name}}</button>
      </nav>
      <div class="tools">
        <label class="field-inline">样本月<input type="month" v-model="month"></label>
        <select v-if="tab!=='advice'" aria-label="关联维度" v-model="group">
          <option v-for="(name,k) in bases" :key="k" :value="k">按{{name}}</option>
        </select>
        <template v-if="tab!=='margin'">
          <template v-if="tab!=='articles'">
            <input v-model.trim.lazy="base" aria-label="基准" placeholder="基准值，留空看全部" size="18">
            <label class="field-inline">同购至少<input type="number" min="1" v-model.lazy="minimum" style="width:5em">笔</label>
          </template>
          <select v-model="members" aria-label="购买人">
            <option value="">默认客群</option><option value="1">仅会员</option><option value="0">含散客</option>
          </select>
          <label class="row-tight"><input type="checkbox" v-model="gifts">含赠品</label>
          <label class="row-tight"><input type="checkbox" v-model="deduct">抵扣期内退货</label>
        </template>
        <select v-if="['margin','change'].includes(tab)" aria-label="对照期" v-model="comparison">
          <option v-for="(text,k) in frequencies" :key="k" :value="k">{{text}}</option>
        </select>
      </div>
      <template v-if="tab==='pairs'">
        <dl v-if="sample" class="paper-band dark">
          <div><dt>有效购物篮</dt><dd>{{numeric(sample.baskets)}}</dd></div>
          <div><dt>多品同购</dt><dd>{{numeric(sample.shared)}}<span>{{percent(sample.shared_bp)}}</span></dd></div>
          <div><dt>篮均实付 · {{currency}}</dt><dd>{{show(sample.average)}}</dd></div>
          <div><dt>合计毛利</dt><dd>{{show(sample.margin)}}</dd></div>
          <div><dt>扣退调整</dt><dd>{{sample.adjusted}}</dd></div>
        </dl>
        <div class="tools">
          <label class="field-inline">优先显示<select v-model="sort">
            <option v-for="(text,k) in pairOrder" :key="k" :value="k">{{text}}</option>
          </select></label>
          <label class="field-inline">每项取<select v-model="top">
            <option v-for="n in [3,5,10,20,0]" :value="n" :key="n">{{n?'前 '+n+' 项':'全部'}}</option>
          </select></label>
          <span class="grow"/>
          <span class="subtle">提升度 1 表示与全店购买率相同</span>
        </div>
        <RecordSet :source="pairs" label="所选样本未形成联购组合" hint="可扩大样本范围或调整最少同购笔数。">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr>
                <th>基准</th><th>关联</th><th class="num">同购 / 基准票</th><th class="num">置信度</th>
                <th class="num">提升度</th><th class="num">支持度</th><th class="num">关联毛利</th><th class="num">整篮实付</th><th>依据</th>
              </tr></thead>
              <tbody><tr v-for="r in items" :key="r.base+'|'+r.related">
                <td><button class="btn-link" @click="focus(r.base)">{{r.base_name}}</button><p v-if="r.base!==r.base_name" class="subtle">{{r.base}}</p></td>
                <td>{{r.related_name}}<p v-if="r.related!==r.related_name" class="subtle">{{r.related}}</p></td>
                <td class="num">{{r.together}} / {{r.exposure}}</td><td class="num">{{percent(r.confidence_bp)}}</td>
                <td class="num">{{numeric(r.lift_bp/10000)}}</td><td class="num">{{percent(r.support_bp)}}</td>
                <td class="num">{{show(r.related_margin)}}</td><td class="num">{{show(r.basket_total)}}</td>
                <td><button class="btn btn-small" @click="proof={base:r.base,related:r.related,title:r.base_name+' · '+r.related_name}">同购票</button></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <template v-else-if="tab==='articles'">
        <div class="tools">
          <label class="field-inline">排序<select v-model="order">
            <option v-for="(text,k) in articleOrders" :key="k" :value="k">{{text}}</option>
          </select></label>
        </div>
        <RecordSet :source="articles">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>商品</th><th class="num">购入</th><th class="num">单购</th><th class="num">带购</th>
                <th class="num">渗透率</th><th class="num">销量</th><th class="num">销售</th><th class="num">毛利</th><th class="num">篮均实收</th><th>查看</th></tr></thead>
              <tbody><tr v-for="r in items" :key="r.article">
                <td><button class="btn-link" @click="focus(r.article)">{{r.name}}</button><p class="subtle">{{r.article}}</p></td>
                <td class="num">{{r.visits}}</td><td class="num">{{r.alone}}</td><td class="num">{{r.shared}}</td>
                <td class="num">{{percent(r.penetration_bp)}}</td><td class="num">{{qty(r.quantity)}}</td>
                <td class="num">{{show(r.net)}}</td><td class="num">{{show(r.margin)}}</td><td class="num">{{show(r.basket_average)}}</td>
                <td><button class="btn btn-small" @click="proof={base:r.article,title:r.name}">原票</button></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <RecordSet v-if="tab==='change'" :source="changes">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>基准</th><th>关联</th><th>动向</th>
              <th class="num">对照期</th><th class="num">本期</th><th class="num">增减笔数</th><th class="num">置信度差</th>
              <th class="num">提升度差</th><th class="num">毛利差</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.base+'|'+r.related">
              <td><button class="btn-link" @click="focus(r.base)">{{r.base}}</button></td>
              <td>{{r.related}}</td><td>{{r.stage==='stable'?'两期均有':r.stage==='new'?'本期新增':'本期消失'}}</td>
              <td class="num">{{r.previous}}</td><td class="num">{{r.current}}</td>
              <td class="num">{{r.delta}}</td><td class="num">{{percent(r.confidence_change)}}</td>
              <td class="num">{{numeric(r.lift_change/10000)}}</td><td class="num">{{show(r.margin_change)}}</td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <Suggestions v-if="tab==='advice'" :query="{...query,group:'sku',base:group==='sku'?base:''}" :month/>
      <Margin v-if="tab==='margin'" :group :month :comparison/>
    </div>
    <SaleProof v-if="proof" :selection="proof" :conditions @close="proof=undefined"/>
  </section>
</template>
