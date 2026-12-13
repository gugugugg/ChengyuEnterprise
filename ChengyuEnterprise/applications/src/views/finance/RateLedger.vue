<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { ArrowUpRight } from 'lucide-vue-next'
import { useList,useRead } from '@/core/lists'
import { type Rate,type RateDetail,type Board,streams,rateColumns,statuses } from '@/core/forex'
import { units,regions,money,stamp } from '@/core/format'
import { shop,today,storeName } from '@/core/station'
import { storeQuery,storeForm } from '@/core/catalog'
import { useJump } from '@/core/params'
import { doc,post } from '@/core/rpc'
import { notify } from '@/core/notices'
import RecordSet from '@/shared/RecordSet.vue'
import DateRange from '@/shared/DateRange.vue'
import StateTag from '@/shared/StateTag.vue'
import Download from '@/shared/Download.vue'
import DocRef from '@/shared/DocRef.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import RateEdit from './RateEdit.vue'

const emit=defineEmits<{open:[id:string]}>()
const {read}=useJump()
const area=ref(shop.value.region)
const purpose=ref('retail')
const date=ref(today.value)
const currency=ref('')
const region=ref('')
const use=ref('')
const state=ref('published')
const source=ref('')
const from=ref('')
const to=ref('')
const selected=ref(read('rate'))
const action=ref('')
const base=shallowRef<Rate>()
const board=useRead<Board>('fx/board',()=>({...storeQuery(),region:area.value,stream:purpose.value,date:date.value}))
const feed=useList<Rate>('fx/rates',()=>({
  currency:currency.value,region:region.value,stream:use.value,source:source.value,history:!state.value,
  status:state.value,from:from.value,to:to.value,
}))
const {data:r,loading,error,refresh:reload}=useRead<RateDetail>(()=>doc('fx/rates',selected.value),storeQuery,()=>!!selected.value)
function reset() {
  region.value=currency.value=use.value=source.value=to.value=from.value=''
  state.value='published'
}
function refresh() {
  board.refresh()
  feed.refresh()
}
function create(item?:Rate) {
  base.value=item
  action.value='new'
}
function saved(item:Rate) {
  action.value=''
  selected.value=item.id
  state.value=item.status
  refresh()
}
async function change(reason:string) {
  const result=await post<Rate>(doc('fx/rates',selected.value,action.value),{...storeForm(),reason})
  notify(result.status==='published'?'已发布牌价':'已撤回牌价',result.currency+'　'+result.rate)
  await reload()
  refresh()
}
function go(id:string) {
  selected.value=''
  emit('open',id)
}
defineExpose({create,refresh})
</script>

<template>
  <section class="surface">
    <div class="tools">
      <h3>适用牌价</h3>
      <input type="date" aria-label="牌价日" v-model="date">
      <select aria-label="营业地区" v-model="area">
        <option v-for="(name,key) in regions" :key :value="key">{{ name }}</option>
      </select>
      <select aria-label="取价用途" v-model="purpose">
        <option v-for="(name,key) in streams" :key :value="key">{{ name }}</option>
      </select>
      <span class="grow"/><span class="gloss">每 1 原币折合人民币元</span>
    </div>
    <AsyncState :loading="board.loading.value" :error="board.error.value" inline @retry="board.refresh">
      <div class="rate-row">
        <div v-for="b in board.data.value?.rates" :key="b.id">
          <div class="row-between">
            <strong>{{ b.currency }} · {{ b.name }}</strong>
            <span class="gloss">{{ b.currency==='CNY'?'集团本位币':(b.carried?'沿用 ':'')+b.date }}</span>
          </div>
          <div class="row-between">
            <span class="price-big">{{ b.rate }}</span>
            <button class="btn-link" v-if="b.currency!=='CNY'" @click="selected=b.id">
              {{ streams[b.stream] }}<ArrowUpRight :size="14"/>
            </button>
          </div>
          <p class="gloss">买入 {{ b.bid }}　卖出 {{ b.ask }}</p>
        </div>
      </div>
    </AsyncState>
  </section>
  <section class="surface">
    <div class="tools">
      <DateRange v-model:from="from" v-model:to="to"/>
      <select v-model="currency" aria-label="报价币种">
        <option value="">全部币种</option><option value="USD">美元</option><option value="JPY">日元</option>
      </select>
      <select v-model="region" aria-label="发布地区">
        <option value="">全部地区</option><option value="*">通用</option>
        <option v-for="(name,key) in regions" :key :value="key">{{ name }}</option>
      </select>
      <select v-model="use" aria-label="牌价用途">
        <option value="">全部用途</option><option v-for="(name,key) in streams" :key :value="key">{{ name }}</option>
      </select>
      <select v-model="state" aria-label="牌价状态">
        <option value="">全部状态</option><option v-for="(term,key) in statuses" :key :value="key">{{ term[0] }}</option>
      </select>
      <input placeholder="来源全称" v-model.trim="source">
      <button class="btn-link" @click="reset">重置</button>
      <span class="grow"/>
      <Download path="fx/rates" :query="feed.params.value" file="汇率簿" :columns="rateColumns"/>
    </div>
    <RecordSet :source="feed" scroll v-slot="{items}" label="暂无该类报价">
      <table class="grid-table">
        <thead><tr>
          <th>日期 / 牌价单号</th><th>原币</th><th>地区 / 用途</th><th class="num">中间价</th>
          <th class="num">买入</th><th class="num">卖出</th><th>来源 / 经办</th><th>状态</th><th class="stick">操作</th>
        </tr></thead>
        <tbody><tr v-for="rate in items" :key="rate.id" class="clickable" @click="selected=rate.id">
          <td><strong class="main-item">{{ rate.date }}</strong><DocRef :code="rate.id"/></td>
          <td>{{ units[rate.currency] }}<span class="aux">{{ rate.currency }}</span></td>
          <td>{{ regions[rate.region]||'通用' }}<span class="aux">{{ streams[rate.stream] }}</span></td>
          <td class="num weight">{{ rate.rate }}</td><td class="num">{{ rate.bid }}</td><td class="num">{{ rate.ask }}</td>
          <td>{{ rate.source }}<span class="aux">{{ rate.author }}</span></td>
          <td><StateTag :value="rate.status" :terms="statuses"/><span class="aux">第 {{ rate.version }} 版</span></td>
          <td class="stick fit"><button class="btn-link">查看</button></td>
        </tr></tbody>
      </table>
    </RecordSet>
  </section>
  <Modal v-if="selected" size="lg" title="牌价修订记录" :subtitle="selected" @close="selected=''">
    <AsyncState :loading :error @retry="reload">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <h3>{{ r.date }}　·　{{ r.currency }} / CNY</h3>
          <StateTag :value="r.status" :terms="statuses"/>
        </div>
        <dl class="detail-grid three">
          <div><dt>中间价</dt><dd class="price">{{ r.rate }}</dd></div>
          <div><dt>买入</dt><dd>{{ r.bid }}</dd></div>
          <div><dt>卖出</dt><dd>{{ r.ask }}</dd></div>
          <div><dt>使用地区</dt><dd>{{ regions[r.region]||'通用' }}</dd></div>
          <div><dt>牌价用途</dt><dd>{{ streams[r.stream] }}</dd></div>
          <div><dt>来源</dt><dd>{{ r.source }}</dd></div>
        </dl>
        <p v-if="r.source_ref||r.batch" class="gloss">来源单号 {{ r.source_ref||'—' }}　导入批次 {{ r.batch||'—' }}</p>
        <p class="notch" v-if="r.reason">{{ r.reason }}</p>
        <h3>同日版本</h3>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>版本</th><th>操作人</th><th>时间</th><th class="num">中间价</th><th>状态</th></tr></thead>
            <tbody><tr v-for="h in r.history" :key="h.id">
              <td><button class="btn-link" @click="selected=h.id">第 {{ h.version }} 版</button></td>
              <td>{{ h.author }}</td><td>{{ stamp(h.issued) }}</td><td class="num">{{ h.rate }}</td>
              <td><StateTag :value="h.status" :terms="statuses"/></td>
            </tr></tbody>
          </table>
        </div>
        <h3>引用月结单 · {{ r.documents.length }}</h3>
        <div v-for="s in r.documents" :key="s.id" class="row-between wrap">
          <DocRef :code="s.id" link @open="go(s.id)"/>
          <span>{{ storeName(s.store_id) }}　{{ s.month }}</span>
          <strong>{{ money(s.net,r.currency) }} {{ r.currency }}</strong>
          <StateTag :value="s.status"/>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn-link negative" v-if="r&&['draft','published'].includes(r.status)" @click="action='withdraw'">撤回牌价</button>
      <span class="grow"/>
      <button class="btn" @click="selected=''">关闭</button>
      <button class="btn" v-if="r" @click="create(r)">据此修订</button>
      <button class="btn-primary" v-if="r?.status==='draft'" @click="action='publish'">发布牌价</button>
    </template>
  </Modal>
  <RateEdit v-if="action==='new'" :initial="base" :date :purpose @close="action=''" @saved="saved"/>
  <Ask v-if="action==='withdraw'" title="撤回牌价" submit="确认撤回" :subtitle="selected" memo="撤回原因"
    :operation="change" danger @close="action=''"/>
  <Ask v-if="action==='publish'" title="发布牌价" submit="确认发布" :subtitle="selected"
    :operation="change" @close="action=''">
    <p>{{ r?.date }}　{{ r?.currency }} 兑人民币　{{ r?.rate }}</p>
  </Ask>
</template>

<style scoped>
.rate-row { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)) }
.rate-row>div { display:grid; gap:9px; padding:var(--space); border-inline-end:1px solid var(--line) }
.rate-row>div:last-child { border:0 }
.rate-row>div>div { flex-wrap:wrap }
@media (max-width:820px) {
  .rate-row { grid-template-columns:1fr }
  .rate-row>div { border-inline-end:0; border-bottom:1px solid var(--line) }
}
</style>
