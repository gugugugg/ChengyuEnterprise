<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { BadgePercent, CalendarDays,Plus,RefreshCw,TicketCheck,UsersRound } from 'lucide-vue-next'
import { useList,useRead } from '@/core/lists'
import { storeQuery } from '@/core/catalog'
import { tierNames } from '@/core/club'
import { type Campaign,type CampaignDetail,mechanisms,stages,brief,schedule,couponValid } from '@/core/marketing'
import { shop,currency } from '@/core/station'
import { useJump } from '@/core/params'
import { numeric,money,ratio } from '@/core/format'
import DocRef from '@/shared/DocRef.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import CampaignPanel from './CampaignPanel.vue'
import CampaignForm from './CampaignForm.vue'
import CouponDesk from './CouponDesk.vue'
import Segments from './Segments.vue'
import CampaignCalendar from './CampaignCalendar.vue'

const {read,consume}=useJump()
const selected=ref(read('id'))
const action=ref('')
const panel=ref<InstanceType<typeof CampaignPanel>>()
const copy=shallowRef<CampaignDetail>()
const issue=shallowRef<Campaign>()
const state=ref(read('status'))
const kind=ref('')
const tier=ref('')
const category=ref('')
const list=useList<Campaign>('promotions',()=>({
  ...storeQuery(),status:state.value,kind:kind.value,tier:tier.value,category:category.value,
}))
const {data:categories}=useRead<string[]>('categories',storeQuery)
function closePanel() {
  selected.value=''
  if (read('id')) consume('id')
}
function start(r?:CampaignDetail) {
  copy.value=r
  action.value='new'
}
function show(id:string) {
  action.value=''
  selected.value=id
}
function offer(r?:Campaign) {
  issue.value=r
  action.value='issue'
}
function created(r:CampaignDetail) {
  state.value=kind.value=tier.value=category.value=list.search.value=''
  list.page.value=1
  list.refresh()
  show(r.id)
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>促销与券</h1><p>{{ shop.name }}　·　活动排期与定向发券</p></div>
      <div class="actions">
        <button class="btn" @click="action='calendar'"><CalendarDays :size="16"/>活动日历</button>
        <button class="btn" @click="action='segments'"><UsersRound :size="16"/>客群投放</button>
        <button class="btn" @click="offer()"><TicketCheck :size="16"/>券务台</button>
        <button class="btn-primary" @click="start()"><Plus :size="16"/>新建活动</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!state" @click="state=''">全部活动</button>
        <button v-for="([v],k) in stages" :key="k" :aria-pressed="state===k" @click="state=k">{{ v }}</button>
      </div>
      <div class="tools">
        <SearchInput v-model="list.search.value" placeholder="活动名称或编号" @submit="list.find"/>
        <select v-model="kind" aria-label="活动类型"><option value="">全部类型</option>
          <option v-for="(label,k) in mechanisms" :value="k" :key="k">{{ label }}</option>
        </select>
        <select v-model="tier" aria-label="限定等级">
          <option value="">全部等级</option><option v-for="t in tierNames" :key="t">{{ t }}</option>
        </select>
        <select v-model="category" aria-label="限定分类">
          <option value="">全部分类</option><option v-for="c in categories" :key="c">{{ c }}</option>
        </select>
        <button class="btn-icon push" @click="list.refresh" aria-label="刷新"><RefreshCw :size="16"/></button>
      </div>
      <RecordSet :source="list" scroll label="没有符合条件的活动">
        <template #empty v-if="!state&&!list.search.value&&!kind&&!category&&!tier">
          <BadgePercent :size="34"/><h3>本店暂无活动</h3>
          <p>可创建满减、指定商品折扣、会员礼券或积分加赠活动。</p>
          <button class="btn" @click="start()">安排首个活动</button>
        </template>
        <template #default="{items}">
        <table class="grid-table">
          <thead><tr><th>活动 / 编号</th><th>优惠规则</th><th>起止日期</th><th>适用范围</th><th class="num">已用预算 · {{ currency }}</th><th>状态</th><th class="stick">操作</th></tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" @click="show(r.id)">
              <td><div class="main-item weight">{{ r.name }}</div><span class="aux"><DocRef :code="r.id" label="活动编号"/></span></td>
              <td class="nowrap">{{ brief(r) }}<span class="aux">{{ mechanisms[r.kind] }} · {{ r.stackable?'可叠加':'独享' }}</span></td>
              <td class="nowrap">{{ r.starts }} 至 {{ r.ends }}<span class="aux">{{ schedule(r) }}</span></td>
              <td>{{ r.category||r.sku||'按清单' }}<span class="aux">{{ r.tier||'不限等级' }}</span></td>
              <td class="num">
                {{ money(r.spent,currency) }}
                <div class="meter" v-if="r.budget"><i :style="{width:ratio(r.spent,r.budget)+'%'}"/></div>
                <span class="aux">{{ r.budget===null?'未设上限':'共 '+money(r.budget,currency) }}</span>
              </td>
              <td><StateTag :terms="stages" :value="r.status"/><span class="aux" v-if="r.kind==='coupon'">已发 {{ numeric(r.issued) }}</span></td>
              <td class="stick fit">
                <div class="row-buttons" @click.stop>
                  <button class="btn-link" @click="show(r.id)">查看</button>
                  <button v-if="couponValid(r)" class="btn-link" @click="offer(r)">发券</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
        </template>
      </RecordSet>
    </section>
    <CampaignPanel ref="panel" v-if="selected" :key="selected" :id="selected" @close="closePanel" @copy="start" @changed="list.refresh" @issue="offer"/>
    <CampaignForm v-if="action==='new'" :source="copy" @close="action=''" @saved="created"/>
    <CouponDesk v-if="action==='issue'" :campaign="issue" @close="action='';list.refresh();panel?.refresh()"/>
    <Segments v-if="action==='segments'" @close="action='';list.refresh()"/>
    <CampaignCalendar v-if="action==='calendar'" @open="show" @close="action=''"/>
  </main>
</template>

<style scoped>
.meter { margin:5px 0 0 auto; width:90px; height:4px; background:var(--mist); border-radius:5px; overflow:hidden }
.meter i { display:block; height:100%; background:var(--sea) }
</style>
