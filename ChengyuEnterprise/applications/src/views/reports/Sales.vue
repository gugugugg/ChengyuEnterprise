<script setup lang="ts">
import { computed,reactive,ref } from 'vue'
import { Filter,RefreshCw,ArrowRight } from 'lucide-vue-next'
import { today,currency,shop } from '@/core/station'
import { shiftDays } from '@/core/format'
import { useRead } from '@/core/lists'
import { type Dimensions } from '@/core/reports'
import { storeQuery } from '@/core/catalog'
import { useJump } from '@/core/params'
import DateRange from '@/shared/DateRange.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import SalesSummary from './SalesSummary.vue'
import SalesCompare from './SalesCompare.vue'
import SalesRanking from './SalesRanking.vue'
import SalesMatrix from './SalesMatrix.vue'
import SalesDetail from './SalesDetail.vue'

const {read}=useJump()
const from=ref(read('from',shiftDays(today.value,-29)))
const to=ref(read('to',today.value))
const tab=ref(read('view','summary'))
const version=ref(0)
const groups=reactive<Record<string,string>>({
  summary:read('group','day'),compare:'category',rank:'sku',matrix:'category',
})
const tabs:Record<string,string>={summary:'销售汇总',compare:'同期比较',rank:'贡献排名',matrix:'交叉分析'}
const {data:dimensions,loading,error,refresh}=useRead<Dimensions>('reports/dimensions',storeQuery)
const group=computed(()=>groups[tab.value])
const field=computed(()=>dimensions.value?.dimensions.find(d=>d.id===group.value))
const query=reactive({
  source:read('source'),method:read('method'),category:read('category'),customer_type:'',product_type:'',
  sku:read('sku'),operator:read('operator'),member_id:read('member'),supplier:read('supplier'),
  brand:'',origin:'',tier:'',campaign:'',shift_id:'',
})
const draft=reactive({...query})
const labels:Record<string,string>={
  source:'来源',method:'收款方式',category:'商品部门',customer_type:'顾客类型',product_type:'明细类型',
  sku:'货号',operator:'营业员',member_id:'会员号',supplier:'供应商编号',brand:'品牌',origin:'产地',
  tier:'会籍等级',campaign:'活动编号',shift_id:'班次号',
}
const customers:Record<string,string>={member:'会员',guest:'散客'}
const scope:Record<string,string>={goods:'实物商品',service:'服务项目'}
const choices=computed<Record<string,Record<string,string>>>(()=>({
  source:dimensions.value?.sources||{},method:dimensions.value?.methods||{},customer_type:customers,product_type:scope,
  category:Object.fromEntries((dimensions.value?.departments||[]).map(r=>[r.name,r.name])),
}))
const keys=Object.keys(query) as (keyof typeof query)[]
const included=computed(()=>keys.filter(k=>query[k]))
const filters=computed(()=>({
  ...storeQuery(),from:from.value,to:to.value,...query,
}))
const selection=ref<{code:string;name:string}>()
const editing=ref(false)
function edit() {
  Object.assign(draft,query)
  editing.value=true
}
function clear() {
  for(const k of keys) draft[k]=''
}
function apply() {
  Object.assign(query,draft)
  editing.value=false
}
function drill(item:{code:string;name:string}) {
  selection.value=item
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>销售报表</h1><p>{{ shop.name }}　·　本币 {{ currency }}　·　按当地营业日统计</p></div>
      <div class="actions">
        <button class="btn" @click="version++"><RefreshCw :size="16"/>刷新</button>
        <RouterLink class="btn" :to="{path:'/hq/orders',query:{from,to}}">销售与售后<ArrowRight :size="15"/></RouterLink>
      </div>
    </header>
    <section class="surface">
      <div class="tools">
        <DateRange v-model:from="from" v-model:to="to" presets/>
        <span class="grow"/>
        <button class="btn" @click="edit"><Filter :size="15"/>筛选 <span v-if="included.length">{{ included.length }}</span></button>
      </div>
      <div class="scope-note row-tight wrap" v-if="included.length">
        <button v-for="k in included" class="tag teal" :key="k" @click="query[k]=''">
          {{ labels[k] }}　{{ choices[k]?.[query[k]]||query[k] }} ×
        </button>
        <button class="btn-link" @click="clear();apply()">清空</button>
      </div>
    </section>
    <AsyncState :error="error" :loading="loading" :empty="!from||!to||from>to" label="请选择完整日期范围" @retry="refresh">
      <section class="surface" v-if="dimensions">
        <div class="tabs">
          <button v-for="(title,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{ title }}</button>
        </div>
        <div class="tools line">
          <label class="field-inline">{{ tab==='matrix'?'行维度':'统计维度' }}
            <select v-model="groups[tab]" aria-label="统计维度">
              <option v-for="d in dimensions.dimensions" :key="d.id" :value="d.id">{{ d.name }}</option>
            </select>
          </label>
          <span class="subtle" v-if="field?.goods">同一小票涉及多组商品时，各组分别记笔。</span>
          <span class="subtle" v-else-if="group==='method'">组合收款按实际渠道拆分。</span>
        </div>
        <template v-if="field">
          <SalesSummary v-if="tab==='summary'" :key="'s'+version" :criteria="filters" :group="group" :chronological="field.chronological" @open="drill"/>
          <SalesCompare v-else-if="tab==='compare'" :key="'c'+version" :criteria="filters" :group="group" :title="field.name" @open="drill"/>
          <SalesRanking v-else-if="tab==='rank'" :key="'r'+version" :criteria="filters" :group="group" :title="field.name" @open="drill"/>
          <SalesMatrix v-else :key="'m'+version" :criteria="filters" :group="group" :title="field.name" :dimensions="dimensions" @open="drill"/>
        </template>
      </section>
    </AsyncState>
    <Modal v-if="editing" title="筛选销售报表" :subtitle="shop.name" submit="应用条件" size="lg" @close="editing=false" @submit="apply">
      <div class="form-grid three">
        <label class="field" v-for="k in keys" :key="k">{{ labels[k] }}
          <select v-if="choices[k]" v-model="draft[k]" :aria-label="labels[k]">
            <option value="">全部</option><option v-for="(v,m) in choices[k]" :key="m" :value="m">{{ v }}</option>
          </select>
          <input v-else v-model.trim="draft[k]" placeholder="不限">
        </label>
        <p v-if="draft.method" class="subtle span-all">收款方式筛选包含该渠道的交易。按收款方式分组可查看拆分金额。</p>
      </div>
      <template #leading><button type="button" class="btn-link" @click="clear">重置条件</button></template>
    </Modal>
    <SalesDetail v-if="selection" :group="group" :criteria="filters" :refcode="selection.code" :title="selection.name" @close="selection=undefined"/>
  </main>
</template>
