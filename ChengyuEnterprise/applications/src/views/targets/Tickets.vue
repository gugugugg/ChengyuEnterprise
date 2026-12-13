<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { current, shortName } from '@/core/district'
import { useRead } from '@/core/lists'
import { stamp, numeric, money, qty } from '@/core/format'
import { reportNumber } from '@/core/reports'
import type { Options, Plan, Receipt, TicketRun } from '@/core/targets'
import Modal from '@/shared/Modal.vue'
import Pager from '@/shared/Pager.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{
  plan:Plan;dictionary:Options;request:{store:string;ref:string;day?:string};at:string
}>()
defineEmits<{close:[]}>()
const page=ref(1)
const size=ref(20)
const ticket=shallowRef<Receipt>()
const {store,ref:item,day}=props.request
const {currency,id}=props.plan
const {data,loading,error,refresh}=useRead<TicketRun>('targets/'+id+'/drill',current(()=>({
  branch:store,ref:item,day,at:props.at,detail:1,page:page.value,limit:size.value,
})))
const methods:Record<string,string>={pos:'柜台',kiosk:'自助',mobile:'线上',terminal:'旧柜'}
function show(r:Receipt){
  return methods[r.source]||r.source
}
</script>

<template>
  <Modal size="xl" :title="shortName(store)+' · '+item" :subtitle="(day||plan.starts+' 至 '+plan.ends)+'　/　'+id" @close="$emit('close')">
    <AsyncState :loading :error :empty="!data?.total" label="该口径下没有小票" @retry="refresh">
      <template v-if="data">
        <div class="actions">
          <b>{{dictionary.metrics[data.metric]}}　{{reportNumber(data.posted,data.metric,currency)}}</b>
          <span class="subtle">共 {{numeric(data.total)}} 笔 · 仅列本目标行范围的商品</span>
        </div>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>业务单号</th><th>营业时间</th><th>来源</th><th>经手人</th><th>会员</th><th class="num">行数</th>
              <th class="num">净额</th><th class="num">毛利</th><th class="num">计入目标</th></tr></thead>
            <tbody><tr v-for="r in data.items" :key="r.id">
              <td><button class="btn-link" @click="ticket=r">{{r.id}}</button></td>
              <td>{{stamp(r.at)}}</td><td>{{show(r)}}</td><td>{{r.operator}}</td><td>{{r.member||'散客'}}</td>
              <td class="num">{{r.items}}</td>
              <td class="num">{{money(r.net,currency)}}</td><td class="num">{{money(r.margin,currency)}}</td>
              <td class="num"><b>{{reportNumber(r.contribution,data.metric,currency)}}</b></td>
            </tr></tbody>
          </table>
        </div>
        <Pager v-model="page" v-model:size="size" :total="data.total" unit="笔"/>
      </template>
    </AsyncState>
  </Modal>
  <Modal v-if="ticket" size="lg" :title="ticket.id" :subtitle="ticket.shift+' · '+show(ticket)+' · '+stamp(ticket.at)" @close="ticket=undefined">
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr><th>货号与商品</th><th>品类</th><th class="num">数量</th><th class="num">单价</th>
          <th class="num">折让</th><th class="num">净额</th><th class="num">税</th><th class="num">毛利</th></tr></thead>
        <tbody><tr v-for="(r,i) in ticket.detail" :key="i">
          <td>{{r.name}}<p class="subtle">{{r.sku}}</p><p v-if="r.action==='refund'">退 · {{r.original}}</p></td>
          <td>{{r.category}}</td><td class="num">{{qty(r.quantity)}} {{r.unit}}</td>
          <td class="num">{{money(r.unit_price,currency)}}</td><td class="num">{{money(r.discount,currency)}}</td>
          <td class="num">{{money(r.net,currency)}}</td><td class="num">{{money(r.tax,currency)}}</td>
          <td class="num">{{money(r.margin,currency)}}</td>
        </tr></tbody>
      </table>
    </div>
  </Modal>
</template>
