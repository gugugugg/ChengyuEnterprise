<script setup lang="ts">
import { computed } from 'vue'
import { money,qty,percent } from '@/core/format'
import type { Quote } from '@/core/trade'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{quote:Quote}>()
defineEmits<{close:[]}>()
const cost=(n:number)=>money(n,props.quote.currency)
const manual=computed(()=>props.quote.discount-props.quote.offers.reduce((n,o)=>n+o.amount,0))
const rates=computed(()=>{
  const by=new Map<number,{bp:number;gross:number;ex:number;tax:number}>()
  for(const row of props.quote.lines) {
    const state=by.get(row.tax_bp)||{bp:row.tax_bp,gross:0,ex:0,tax:0}
    state.gross+=row.net
    state.ex+=row.ex_tax
    state.tax+=row.tax
    by.set(row.tax_bp,state)
  }
  return [...by.values()]
})
</script>

<template>
  <Modal title="优惠与税额" :subtitle="'本单 '+quote.lines.length+' 行　·　'+quote.currency" size="lg" @close="$emit('close')">
    <div class="stack-wide">
      <div class="stack-tight">
        <div class="row-between" v-if="manual"><span>柜台折让</span><span>{{ cost(manual) }}</span></div>
        <div v-for="o in quote.offers" :key="o.id" class="row-between">
          <span>{{ o.name }} <small>{{ o.coupon }}</small></span><span>{{ cost(o.amount) }}</span>
        </div>
        <div class="row-between"><strong>优惠合计</strong><strong class="price warning">{{ cost(quote.discount) }}</strong></div>
      </div>
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>商品</th><th class="num">数量</th><th class="num">原价合计</th><th class="num">优惠</th><th class="num">税额</th><th class="num">实收</th></tr></thead>
          <tbody><tr v-for="r in quote.lines" :key="r.position">
            <td>{{ r.name }}</td><td class="num">{{ qty(r.qty_milli) }} {{ r.unit }}</td>
            <td class="num">{{ cost(r.gross) }}</td><td class="num">{{ cost(r.discount) }}</td>
            <td class="num">{{ cost(r.tax) }}</td><td class="num weight">{{ cost(r.net) }}</td>
          </tr></tbody>
        </table>
      </div>
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>税率</th><th class="num">不含税金额</th><th class="num">税额</th><th class="num">含税金额</th></tr></thead>
          <tbody><tr v-for="r in rates" :key="r.bp">
            <td>{{ percent(r.bp) }}</td><td class="num">{{ cost(r.ex) }}</td>
            <td class="num">{{ cost(r.tax) }}</td><td class="num">{{ cost(r.gross) }}</td>
          </tr></tbody>
          <tfoot><tr><td>合计</td><td class="num">{{ cost(quote.ex_tax) }}</td><td class="num">{{ cost(quote.tax) }}</td><td class="num">{{ cost(quote.net) }}</td></tr></tfoot>
        </table>
      </div>
    </div>
  </Modal>
</template>
