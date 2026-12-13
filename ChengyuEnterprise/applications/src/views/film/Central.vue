<script setup lang="ts">
import { ref } from 'vue'
import { Files, LibraryBig, RefreshCw } from 'lucide-vue-next'
import { current, shortName } from '@/core/district'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { currency, online, today } from '@/core/station'
import { models, categories, purposes, registerStates, usage, bounds, sizes, type Catalogue, type Loan, type Notice } from '@/core/film'
import { money, numeric, stamp } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import CatalogueSearch from './CatalogueSearch.vue'
import Registration from './Registration.vue'

interface Sum {
  code:string;entries:number;rolls:number;net:number;sales:number;refunded:number
  tax:number;posted:number;billed:number;bytes_used:number
}
const groups:Record<string,string>={
  home:'保管门店',kind:'单据类别',purpose:'联次',day:'营业日',month:'月份',time:'营业小时',section:'部门',model:'机型',
}
const jump=useJump()
const tab=ref(jump.read('tab','incoming'))
const code=ref(jump.read('id'))
const home=ref('')
const status=ref('')
const term=ref('')
const pending=ref(false)
const latest=ref(false)
const model=ref('')
const group=ref('home')
const copies=ref(false)
const start=ref('')
const end=ref('')
const overdue=ref(false)
const outlet=ref('')
const book=ref<InstanceType<typeof CatalogueSearch>>()
const records=useList<Catalogue>('film-index',current(()=>({
  home:home.value,model:model.value,status:status.value,unbalanced:pending.value?1:undefined,
  latest:latest.value?1:undefined,from:start.value,to:end.value,
})),{enabled:()=>!!online.value&&tab.value==='incoming'})
const totals=useRead<{group:string;items:Sum[];totals:Sum;originals:number}>('film-index/stats',current(()=>({
  group:group.value,home:home.value,model:model.value,copies:copies.value?1:undefined,from:start.value,to:end.value,
})),()=>!!online.value&&tab.value==='summary')
const notices=useList<Notice>('film-index/notices',current(()=>({
  origin:home.value,outlet:outlet.value,status:term.value,overdue:overdue.value?1:undefined,
})),{enabled:()=>!!online.value&&tab.value==='notices'})
function label(key:string) {
  if(group.value==='home')return shortName(key)
  if(group.value==='kind')return categories[key]
  if(group.value==='model')return models[key]
  if(group.value==='purpose')return purposes[key]
  if(group.value==='time')return String(key).padStart(2,'0')+':00'
  return key
}
function refresh() {
  if(tab.value==='incoming')records.refresh()
  else if(tab.value==='summary')totals.refresh()
  else if(tab.value==='notices')notices.refresh()
  else book.value?.reload()
}
function reset(){
  home.value=status.value=model.value=term.value=outlet.value=start.value=end.value=''
  latest.value=pending.value=overdue.value=copies.value=false
  records.search.value=''
}
function open(r:Loan) {
  jump.move('/hq/visits',{id:r.id})
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>档案总目</h1><p>阅卷中心　/　{{today}}　·　{{online?'收件与异地调阅':'线路未接通'}}</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="jump.move('/hq/films')"><Files :size="16"/>门店卷册</button>
        <button class="btn-primary" @click="jump.move('/hq/visits')"><LibraryBig :size="16"/>调阅登记</button>
      </div>
    </header>
    <div v-if="!online" class="attention-line">请在门店同步中恢复线路，或到本店卷册调阅。</div>
    <div class="surface" v-else>
      <nav class="tabs">
        <button :aria-pressed="tab==='incoming'" @click="tab='incoming'">收件登记</button>
        <button :aria-pressed="tab==='lookup'" @click="tab='lookup'">凭单检索</button>
        <button :aria-pressed="tab==='summary'" @click="tab='summary'">档案汇总</button>
        <button :aria-pressed="tab==='notices'" @click="tab='notices'">调阅回执</button>
      </nav>
      <div v-if="tab!=='lookup'" class="tools">
        <SearchInput v-if="tab==='incoming'" placeholder="卷名、卷号或登记号" v-model="records.search.value" @submit="records.find"/>
        <ShopSelect label="保管门店" empty="全部保管店" v-model="home" :currency="tab==='summary'?currency:undefined"/>
        <template v-if="tab==='notices'">
          <ShopSelect label="申请门店" empty="全部申请店" v-model="outlet"/>
          <select v-model="term" aria-label="调阅进度">
            <option value="">全部进度</option>
            <option v-for="([title],k) in usage" :key="k" :value="k">{{title}}</option>
          </select>
          <label class="row-tight"><input type="checkbox" v-model="overdue">仅逾期</label>
        </template>
        <template v-else>
          <select v-if="tab==='incoming'" v-model="status" aria-label="收件状态">
            <option value="">全部状态</option>
            <option v-for="([title],k) in registerStates" :key="k" :value="k">{{title}}</option>
          </select>
          <select v-else v-model="group" aria-label="分组">
            <option v-for="(title,k) in groups" :key="k" :value="k">按{{title}}</option>
          </select>
          <select v-model="model" aria-label="机型">
            <option value="">全部机型</option>
            <option v-for="(title,k) in models" :key="k" :value="k">{{title}}</option>
          </select>
          <input type="date" v-model="start" aria-label="营业起日"><span>至</span><input type="date" v-model="end" aria-label="营业讫日">
          <template v-if="tab==='incoming'">
            <label class="row-tight"><input type="checkbox" v-model="latest">只看最新</label>
            <label class="row-tight"><input type="checkbox" v-model="pending">有金额差异</label>
          </template>
          <label class="row-tight" v-else><input type="checkbox" v-model="copies">按联次重复计数</label>
        </template>
        <button class="btn-link" @click="reset">重置</button>
      </div>
      <RecordSet v-if="tab==='incoming'" :source="records" label="未收到符合条件的卷册" hint="门店封卷后可从卷首递送目录。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>登记号与卷名</th><th>保管店</th><th>期间与机型</th><th class="num">份数</th>
              <th class="num">营业额</th><th class="num">差额</th><th>收件状态</th><th>递送</th><th class="stick">操作</th></tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.code">
                <td><button class="btn-link" @click="code=r.code">{{r.label}}</button><span class="aux mono">{{r.code}}</span></td>
                <td>{{shortName(r.home)}}<span class="aux">第 {{r.version_no}} 批</span></td>
                <td>{{bounds(r.start_day,r.through)}}<span class="aux">{{models[r.model]}}</span></td><td class="num">{{numeric(r.originals)}}</td>
                <td class="num">{{money(r.net,r.currency,true)}}</td>
                <td class="num" :class="{danger:r.gap!==0}">{{money(r.gap,r.currency)}}</td>
                <td><StateTag :value="r.status" :terms="registerStates"/></td>
                <td>{{r.sender}}<span class="aux nowrap">{{stamp(r.submitted)}}</span></td>
                <td class="stick"><button class="btn-link" @click="code=r.code">{{r.status==='received'?'签收':'查登记'}}</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
      <CatalogueSearch v-else-if="tab==='lookup'" ref="book" :initial="jump.read('number')" @folder="id=>code=id" @created="open"/>
      <RecordSet v-else-if="tab==='notices'" :source="notices" label="暂未收到调阅回单">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>申请号</th><th>保管店</th><th>申请店</th><th>调阅人</th><th>份 / 页</th><th>印联</th><th>借至</th><th>进度</th></tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.notice">
                <td><button class="stub-number" @click="jump.move('/hq/visits',{id:r.notice})">{{r.notice}}</button>
                  <span class="aux">{{stamp(r.issued)}}</span></td>
                <td>{{shortName(r.origin)}}<span class="aux">{{r.label}}</span></td><td>{{shortName(r.outlet)}}</td><td>{{r.reader}}</td>
                <td>{{r.originals}} / {{r.pages}}</td><td>{{r.impressions}}</td><td>{{r.expires||'—'}}</td>
                <td><StateTag :terms="usage" :value="r.status"/></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
      <AsyncState v-else :loading="totals.loading.value" :error="totals.error.value" @retry="totals.refresh"
        :empty="!totals.data.value?.items.length" label="所选期间没有列册数据" :hint="'本页按 '+currency+' 统计'">
        <template v-if="totals.data.value">
          <dl class="paper-band">
            <div><dt>目录卡</dt><dd>{{numeric(totals.data.value.originals)}}<span>张</span></dd></div>
            <div><dt>计入统计</dt><dd>{{numeric(totals.data.value.totals.entries)}}<span>件</span></dd></div>
            <div><dt>营业净额 · {{currency}}</dt><dd>{{money(totals.data.value.totals.net,currency)}}</dd></div>
            <div><dt>票面税额</dt><dd>{{money(totals.data.value.totals.tax,currency)}}</dd></div>
          </dl>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>{{groups[group]}}</th><th class="num">卷 / 件</th><th class="num">销售</th><th class="num">退款</th>
                <th class="num">净额</th><th class="num">税额</th><th class="num">凭证</th><th class="num">开票</th><th class="num">正文</th></tr></thead>
              <tbody>
                <tr v-for="r in totals.data.value.items" :key="r.code">
                  <td>{{label(r.code)}}</td><td class="num">{{r.rolls}} / {{numeric(r.entries)}}</td>
                  <td class="num">{{money(r.sales,currency)}}</td><td class="num">{{money(r.refunded,currency)}}</td>
                  <td class="num"><strong>{{money(r.net,currency)}}</strong></td><td class="num">{{money(r.tax,currency)}}</td>
                  <td class="num">{{money(r.posted,currency)}}</td><td class="num">{{money(r.billed,currency)}}</td><td class="num">{{sizes(r.bytes_used)}}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <footer class="paper-control">
            <span>按{{groups[group]}}统计 · {{currency}}</span>
            <span class="gloss">{{copies?'同一凭单按列册联次分别计入。':'同一凭单按最近列册的留存联统计。'}}</span>
          </footer>
        </template>
      </AsyncState>
    </div>
    <Registration v-if="code" :code="code" @created="open" @updated="refresh" @close="code='';jump.consume('id')"/>
  </section>
</template>
