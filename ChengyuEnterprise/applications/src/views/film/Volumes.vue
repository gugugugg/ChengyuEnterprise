<script setup lang="ts">
import { ref } from 'vue'
import { BookOpenText, Boxes, Plus, RefreshCw, Search, SlidersHorizontal } from 'lucide-vue-next'
import { today, shop, storeShort } from '@/core/station'
import { bounds, categories, films, models, purposes, leaves, type IndexSlip, type Roll } from '@/core/film'
import { current } from '@/core/district'
import { money, numeric, stamp } from '@/core/format'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import RollDrawer from './RollDrawer.vue'
import Compose from './Compose.vue'
import Slip from './Slip.vue'

const jump=useJump()
const id=ref(jump.read('id'))
const compose=ref(false)
const tab=ref(jump.read('ref')?'receipts':'rolls')
const detail=ref<IndexSlip>()
const state=ref('')
const purpose=ref('')
const model=ref('')
const kind=ref('')
const from=ref('')
const to=ref('')
const filters=ref(false)
const number=ref(jump.read('ref'))
const sku=ref('')
const member=ref('')
const account=ref('')
const shift=ref('')
const series=useList<Roll>('films',current(()=>({
  state:state.value,template:model.value,purpose:purpose.value,from:from.value,to:to.value,
})),{enabled:()=>tab.value==='rolls'})
const search=useList<IndexSlip>('film-search',current(()=>({
  kind:kind.value,number:number.value,sku:sku.value,member:member.value,account:account.value,
  shift:shift.value,from:from.value,to:to.value,
})),{enabled:()=>tab.value==='receipts'})
function clear() {
  state.value=purpose.value=model.value=kind.value=from.value=to.value=''
  sku.value=member.value=account.value=number.value=shift.value=''
  search.search.value=series.search.value=''
  jump.consume('ref')
}
function refresh() {
  if (tab.value==='rolls') series.refresh()
  else search.refresh()
}
function created(item:Roll) {
  compose.value=false
  tab.value='rolls'
  clear()
  series.page.value=1
  id.value=item.id
  refresh()
}
function open(key:string) {
  detail.value=undefined
  id.value=key
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>编卷与复阅</h1><p>{{storeShort(shop)}}　/　{{today}}　·　营业留存联</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="jump.move('/hq/boxroom')"><Boxes :size="16"/>资料柜</button>
        <button class="btn-primary" @click="compose=true"><Plus :size="16"/>编一卷</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="tab==='rolls'" @click="tab='rolls'"><BookOpenText :size="16"/>本店营业卷</button>
        <button :aria-pressed="tab==='receipts'" @click="tab='receipts'"><Search :size="16"/>查找原件</button>
      </nav>
      <div class="tools">
        <template v-if="tab==='rolls'">
          <SearchInput v-model="series.search.value" placeholder="输入卷名、卷号或备注" @submit="series.find"/>
          <select aria-label="制卷状态" v-model="state">
            <option value="">全部状态</option>
            <option v-for="([label],key) in films" :key="key" :value="key">{{label}}</option>
          </select>
          <select aria-label="联次" v-model="purpose">
            <option value="">全部联次</option>
            <option v-for="(label,key) in purposes" :key="key" :value="key">{{label}}</option>
          </select>
        </template>
        <template v-else>
          <SearchInput v-model="search.search.value" placeholder="单据、经办人、事由或题签" @submit="search.find"/>
          <input v-model.trim="number" aria-label="精确单号" placeholder="原业务号">
          <select v-model="kind" aria-label="原件类别">
            <option value="">全部单据</option>
            <option v-for="(title,key) in categories" :key="key" :value="key">{{title}}</option>
          </select>
        </template>
        <button class="btn" :aria-expanded="filters" @click="filters=!filters"><SlidersHorizontal :size="15"/>筛选</button>
        <button class="btn-link" @click="clear">重置</button>
      </div>
      <div v-if="filters" class="tools">
        <label class="row-tight">营业日 <input v-model="from" type="date" aria-label="起日"></label>
        <label class="row-tight">至 <input v-model="to" type="date" aria-label="讫日"></label>
        <select v-if="tab==='rolls'" v-model="model" aria-label="机型">
          <option value="">全部机型</option>
          <option v-for="(label,key) in models" :key="key" :value="key">{{label}}</option>
        </select>
        <template v-else>
          <input v-model.trim="sku" placeholder="商品编码" aria-label="商品编码">
          <input v-model.trim="member" placeholder="会员号" aria-label="会员号">
          <input v-model.trim="account" placeholder="科目号" aria-label="科目号">
          <input v-model.trim="shift" placeholder="班次" aria-label="班次">
        </template>
      </div>
      <RecordSet v-if="tab==='rolls'" :source="series" label="尚无符合条件的营业卷"
        hint="按日期选取已发生的销售、退货和凭证，编成一卷留存。">
        <template #default="{items}">
          <table class="grid-table">
            <thead>
              <tr><th>营业卷</th><th>期间与联次</th><th>状态</th><th class="num">原件 / 页</th>
                <th class="num">营业额</th><th>制卷人</th><th>保管位置</th><th class="stick">操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in items" :key="item.id">
                <td>
                  <button class="btn-link" @click="open(item.id)">{{item.label}}</button>
                  <span class="aux mono">{{item.id}}</span>
                </td>
                <td class="nowrap">{{bounds(item.start_date,item.end_date)}}<span class="aux">{{purposes[item.purpose]}} · {{models[item.template]}}</span></td>
                <td><StateTag :value="item.state" :terms="films"/></td>
                <td class="num">{{numeric(item.originals)}} / {{item.leaves||'—'}}</td>
                <td class="num">{{item.leaves?money(item.net,item.currency):'—'}}</td>
                <td>{{item.creator}}<span class="aux">{{stamp(item.created)}}</span></td>
                <td>
                  <button v-if="item.box" class="btn-link" @click="jump.move('/hq/boxroom',{box:item.box})">{{item.box_title}} · {{item.box_slot}} 格</button>
                  <span v-else class="gloss">{{item.section||'—'}}</span>
                </td>
                <td class="stick"><button class="btn-link" @click="open(item.id)">{{item.state==='selected'?'缩印':item.state==='prepared'?'核样':'查卷'}}</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else :source="search" label="未查到已封卷的原件" hint="请核实原单所属网点和营业日期。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>原单</th><th>参照单号</th><th>营业日</th><th>经办人</th><th class="num">金额</th><th>所在卷</th><th>页码</th><th class="stick">操作</th></tr></thead>
            <tbody>
              <tr v-for="row in items" :key="row.volume+':'+row.serial">
                <td><button class="stub-number" @click="detail=row">{{row.reference}}</button><span class="aux">{{row.title}} · {{row.subject}}</span></td>
                <td><button class="stub-number" v-if="row.parent" @click="number=row.parent">{{row.parent}}</button><template v-else>—</template></td>
                <td>{{row.day}}</td><td>{{row.operator||'—'}}</td><td class="num">{{money(row.amount,row.currency)}}</td>
                <td><button class="btn-link" @click="open(row.volume)">{{row.label}}</button><span class="aux mono">{{row.volume}}</span></td>
                <td>{{leaves(row.leaf,row.span)}}</td>
                <td class="stick"><button class="btn-link" @click="detail=row">调原件</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <Compose v-if="compose" @close="compose=false" @done="created"/>
    <RollDrawer v-if="id" :id="id" :view="jump.read('view')" @close="id='';jump.consume('id','view')" @refresh="refresh"/>
    <Slip v-if="detail" :volume="detail.volume" :serial="detail.serial" @close="detail=undefined"/>
  </section>
</template>
