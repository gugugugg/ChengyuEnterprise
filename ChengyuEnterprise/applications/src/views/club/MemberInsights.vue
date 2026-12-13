<script setup lang="ts">
import { computed,ref } from 'vue'
import { useRead,useList } from '@/core/lists'
import { doc } from '@/core/rpc'
import { storeName,today,workstation } from '@/core/station'
import { type Currency,money,numeric,qty,ratio,shortDate,stamp } from '@/core/format'
import { type CustomerActivity,type Profile } from '@/core/club'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import DateRange from '@/shared/DateRange.vue'

interface Ticket {
  id:string
  created_at:string
  store_id:string
  member_id:string
  status:string
  currency:Currency
  net:number
  refunded:number
}
const props=defineProps<{person:Profile}>()
const start=ref(today.value.slice(0,7)+'-01')
const end=ref(today.value)
const {data:activity,loading,error,refresh}=useRead<CustomerActivity>(
  doc('members',props.person.id,'overview'),()=>({from:start.value,to:end.value}))
const tickets=useList<Ticket>(doc('members',props.person.id,'orders'),{},{size:10})
const largest=computed(()=>Math.max(0,...(activity.value?.categories.map(r=>r.amount)||[])))
</script>

<template>
  <section class="stack-wide">
    <div class="row-between wrap">
      <h3>消费分析</h3>
      <DateRange v-model:from="start" v-model:to="end" presets/>
    </div>
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <template v-if="activity">
        <dl class="detail-grid three">
          <div><dt>到店天数 / 笔数</dt><dd>{{ activity.visiting_days }} 天 / {{ numeric(activity.tickets) }} 笔</dd></div>
          <div><dt>净消费 · {{ activity.currency }}</dt><dd>{{ money(activity.net,activity.currency) }}</dd></div>
          <div><dt>累计优惠</dt><dd>{{ money(activity.savings,activity.currency) }}</dd></div>
          <div><dt>客单价</dt><dd>{{ activity.tickets?money(Math.round(activity.sales/activity.tickets),activity.currency):'—' }}</dd></div>
          <div><dt>售后退款</dt><dd>{{ money(activity.returns,activity.currency) }}</dd></div>
          <div><dt>抵扣积分</dt><dd>{{ numeric(activity.points_used) }}</dd></div>
        </dl>
        <div v-if="activity.categories.length" class="form-grid">
          <div class="stack-tight">
            <h3>偏好分类</h3>
            <div v-for="item in activity.categories" :key="item.category">
              <div class="row-between">
                <span>{{ item.category }}</span><span class="num">{{ money(item.amount,activity.currency) }}</span>
              </div>
              <div class="bar"><i :style="{width:ratio(item.amount,largest)+'%'}"/></div>
            </div>
          </div>
          <div class="stack-tight">
            <h3>常购商品</h3>
            <div v-for="item in activity.frequent" :key="item.sku" class="row-between">
              <span>{{ item.name }}<span class="aux">{{ item.sku }} · 数量 {{ qty(item.qty_milli) }}</span></span>
              <span class="nowrap">{{ item.times }} 次</span>
            </div>
          </div>
        </div>
        <div v-if="activity.visits.length" class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>购物门店</th><th>最近消费</th><th class="num">笔数</th><th class="num">消费额</th></tr></thead>
            <tbody><tr v-for="v in activity.visits" :key="v.store_id">
              <td>{{ storeName(v.store_id) }}</td><td>{{ shortDate(v.last_visit) }}</td>
              <td class="num">{{ numeric(v.visits) }}</td><td class="num">{{ money(v.total,activity.currency) }}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
    </AsyncState>
    <h3>历次交易</h3>
    <div class="surface">
      <RecordSet :source="tickets" compact label="暂无购物记录" v-slot="{items}">
        <table class="grid-table">
          <thead><tr><th>小票号 / 时间</th><th>门店</th><th class="num">实收</th><th class="num">已退</th><th>状态</th></tr></thead>
          <tbody><tr v-for="t in items" :key="t.id">
            <td>
              <RouterLink :to="{path:'/'+workstation.role+'/orders',query:{id:t.id}}" class="btn-link mono">{{ t.id }}</RouterLink>
              <span class="aux">{{ stamp(t.created_at) }}</span>
            </td>
            <td>{{ storeName(t.store_id) }}<span v-if="t.member_id!==person.id" class="aux">原会员 {{ t.member_id }}</span></td>
            <td class="num">{{ money(t.net,t.currency,true) }}</td><td class="num">{{ money(t.refunded,t.currency) }}</td>
            <td><StateTag :value="t.status"/></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </div>
  </section>
</template>

<style scoped>
.bar { height: 6px; margin-top: 5px; background: var(--mist); border-radius: 5px }
.bar i { display:block; height:100%; border-radius:inherit; background: var(--sea) }
</style>
