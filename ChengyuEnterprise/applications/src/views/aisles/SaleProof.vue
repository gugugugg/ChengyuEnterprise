<script setup lang="ts">
import { shallowRef } from 'vue'
import { current,shortName } from '@/core/district'
import { useList } from '@/core/lists'
import { currency } from '@/core/station'
import { stamp,qty,money } from '@/core/format'
import type { Query } from '@/core/rpc'
import type { Bill } from '@/core/merchandise'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{conditions:Query;selection:{base:string;related?:string;title:string}}>()
defineEmits<{close:[]}>()
const list=useList<Bill>('reports/baskets/receipts',current(()=>({
  ...props.conditions,base:props.selection.base,related:props.selection.related,
})))
const receipt=shallowRef<Bill>()
</script>

<template>
  <Modal :title="selection.title" size="lg" :subtitle="'原小票 · '+conditions.month" @close="$emit('close')">
    <RecordSet :source="list">
      <template #default="{items}">
        <table class="grid-table">
          <thead><tr><th>小票</th><th>门店</th><th>会员</th><th class="num">品种</th><th class="num">合计数量</th>
            <th class="num">实付</th><th class="num">毛利</th></tr></thead>
          <tbody><tr v-for="r in items" :key="r.ticket">
            <td><button class="btn-link" @click="receipt=r">{{r.ticket}}</button><p class="subtle">{{stamp(r.at)}}</p></td>
            <td>{{shortName(r.store)}}</td><td>{{r.member||'散客'}}</td>
            <td class="num">{{r.distinct}}</td><td class="num">{{qty(r.quantity)}}</td>
            <td class="num">{{money(r.total,currency)}}</td><td class="num">{{money(r.margin,currency)}}</td>
          </tr></tbody>
        </table>
      </template>
    </RecordSet>
  </Modal>
  <Modal v-if="receipt" :title="receipt.ticket" :subtitle="stamp(receipt.at)" @close="receipt=undefined">
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr><th>商品</th><th class="num">数量</th><th class="num">实收</th><th class="num">毛利</th></tr></thead>
        <tbody><tr v-for="r in receipt.lines" :key="r.line">
          <td>{{r.name}}<p class="subtle">{{r.sku}}</p></td><td class="num">{{qty(r.quantity)}} {{r.unit}}</td>
          <td class="num">{{money(r.net,currency)}}</td><td class="num">{{money(r.margin,currency)}}</td>
        </tr></tbody>
      </table>
    </div>
  </Modal>
</template>
