<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { Search } from 'lucide-vue-next'
import { read, shortName } from '@/core/district'
import { useAction } from '@/core/notices'
import { money, milli, qty, stamp, type Currency } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

interface Match {
  reference:string
  currency:Currency
  debit:number
  credit:number
  statements:{
    store_id:string
    voucher:string
    business_day:string
    state:string
    memo:string
    debit:number
    credit:number
    recorded_at:string
  }[]
}
interface Supply {
  sku:string
  quantity:number
  available:number
  shortfall:number
  offers:{
    store:string
    warehouse:string
    desk:string
    available:number
    meets:boolean
    name:string
    unit:string
    primary_bin:string
    book_stock:number
    movement:number
  }[]
}

const props=defineProps<{initial:string;kind:'supply'|'accounts'}>()
const emit=defineEmits<{close:[];open:[id:string,store:string]}>()
const {working,perform,reason}=useAction()
const term=ref(props.initial)
const amount=ref('1')
const vouchers=shallowRef<Match>()
const supplies=shallowRef<Supply>()
function query() {
  perform(async()=>{
    if (props.kind==='accounts') {
      vouchers.value=await read<Match>('agency/accounts',{reference:term.value})
    } else {
      supplies.value=await read<Supply>('agency/supply',{sku:term.value,quantity:milli(amount.value)})
    }
  },true)
}
if (term.value) query()
</script>

<template>
  <Modal :title="kind==='accounts'?'凭证联查':'各仓供货查询'" subtitle="按已接管的地区存根查询" size="lg"
      :pending="working" :error="reason" @close="emit('close')">
    <div class="stack">
      <div class="row-tight wrap">
        <input v-model.trim="term" :placeholder="kind==='accounts'?'原业务单号':'商品货号'" @keydown.enter.prevent="query">
        <label class="row-tight" v-if="kind==='supply'">需求量
          <input type="number" v-model="amount" step=".001" min="0.001" @keydown.enter.prevent="query">
        </label>
        <button class="btn-primary" :disabled="!term||working" @click="query"><Search :size="15"/>查询</button>
      </div>
      <template v-if="vouchers">
        <div class="row-between wrap">
          <span class="mono">{{vouchers.reference}}</span>
          <strong>借 {{money(vouchers.debit,vouchers.currency,true)}}　贷 {{money(vouchers.credit,vouchers.currency,true)}}</strong>
        </div>
        <div class="grid-wrap" v-if="vouchers.statements.length">
          <table class="grid-table">
            <thead><tr><th>记账店</th><th>会计凭证</th><th>状态</th><th class="num">借方</th><th class="num">贷方</th></tr></thead>
            <tbody>
              <tr v-for="row in vouchers.statements" :key="row.voucher">
                <td class="nowrap">{{shortName(row.store_id)}}<span class="aux">{{row.business_day}}</span></td>
                <td>
                  <button class="stub-number" @click="emit('open',row.voucher,row.store_id)">{{row.voucher}}</button>
                  <span class="aux">{{row.memo}} · {{stamp(row.recorded_at)}}</span>
                </td>
                <td><StateTag :value="row.state"/></td>
                <td class="num">{{money(row.debit,vouchers.currency)}}</td><td class="num">{{money(row.credit,vouchers.currency)}}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="attention-line">没有关联的已交接凭证。</p>
      </template>
      <template v-if="supplies">
        <div class="row-between wrap">
          <strong>{{supplies.sku}}　{{supplies.offers[0]?.name}}</strong>
          <span>需求 {{qty(supplies.quantity)}}　可供 {{qty(supplies.available)}}　缺口 {{qty(supplies.shortfall)}}</span>
        </div>
        <div class="grid-wrap" v-if="supplies.offers.length">
          <table class="grid-table">
            <thead><tr>
              <th>调出仓</th><th>承办岗位</th><th>货位</th><th class="num">区域可供</th><th class="num">仓库现数</th><th class="num">变动</th>
            </tr></thead>
            <tbody>
              <tr v-for="row of supplies.offers" :key="row.warehouse">
                <td><button class="btn-link" @click="emit('open',supplies.sku,row.store)">{{row.warehouse}}</button></td>
                <td>{{row.desk}}<span class="aux">{{shortName(row.store)}}</span></td>
                <td>{{row.primary_bin}}</td>
                <td class="num" :class="{success:row.meets}">{{qty(row.available)}} {{row.unit}}</td>
                <td class="num">{{qty(row.book_stock)}}</td>
                <td class="num" :class="{warning:row.movement}">{{qty(row.movement)}}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="attention-line">没有查到该货号的仓卡。</p>
      </template>
    </div>
  </Modal>
</template>
