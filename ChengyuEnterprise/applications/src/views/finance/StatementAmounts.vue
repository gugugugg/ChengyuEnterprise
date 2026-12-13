<script setup lang="ts">
import { computed,ref } from 'vue'
import { type Estimate,type StatementDetail,calculation } from '@/core/forex'
import { money,signedMoney } from '@/core/format'
import { payments } from '@/core/labels'
import { storeName } from '@/core/station'
import DocRef from '@/shared/DocRef.vue'

const props=defineProps<{data:Estimate|StatementDetail; live?:boolean}>()
defineEmits<{day:[date:string]}>()
const view=ref('calendar')
const unit=computed(()=>props.data.currency)
const primary=computed(()=>props.data.net-props.data.tax-props.data.cost)
const translated=computed(()=>props.data.cny_net-props.data.cny_tax-props.data.cny_cost)
const channelTotal=computed(()=>props.data.channels.reduce((n,r)=>n+r.cny_net,0))
</script>

<template>
  <div class="stack">
    <div class="row-between wrap">
      <h3>{{ storeName(data.store_id) }}</h3>
      <span class="gloss">{{ data.month }}　截止 {{ data.cutoff }}　·　{{ calculation[data.method] }}</span>
    </div>
    <dl class="ribbon">
      <div><dt>原币净额 · {{ unit }}</dt><dd>{{ money(data.net,unit) }}</dd></div>
      <div><dt>折合人民币元</dt><dd class="price">{{ money(data.cny_net) }}</dd></div>
      <div><dt>逐日与期间折算差异</dt><dd>{{ signedMoney(data.difference,'CNY') }}</dd></div>
    </dl>
    <div class="row-between wrap" v-if="unit!=='CNY'">
      <span class="gloss">
        {{ data.method==='average'?'均值':'截止日牌价' }}　<strong>{{ data.exchange_rate }}</strong>
        <template v-if="data.method!=='average'">　{{ data.rate_date }}</template>
      </span>
      <DocRef :code="data.rate_id" label="牌价单"/>
    </div>
    <p class="warning" v-if="data.pending">尚有 {{ data.pending }} 张销售或退货单待上传。</p>
    <div class="grid-wrap line">
      <table class="grid-table">
        <thead><tr>
          <th>口径</th><th class="num">销售</th><th class="num">退货</th><th class="num">净额</th>
          <th class="num">税额</th><th class="num">成本</th><th class="num">毛利</th>
        </tr></thead>
        <tbody>
          <tr>
            <td>原币 · {{ unit }}</td><td class="num">{{ money(data.sales,unit) }}</td>
            <td class="num">{{ money(data.refunds,unit) }}</td><td class="num">{{ money(data.net,unit) }}</td>
            <td class="num">{{ money(data.tax,unit) }}</td><td class="num">{{ money(data.cost,unit) }}</td>
            <td class="num weight">{{ money(primary,unit) }}</td>
          </tr>
          <tr v-if="unit!=='CNY'">
            <td>报送 · CNY</td><td class="num">{{ money(data.cny_sales) }}</td>
            <td class="num">{{ money(data.cny_refunds) }}</td><td class="num">{{ money(data.cny_net) }}</td>
            <td class="num">{{ money(data.cny_tax) }}</td><td class="num">{{ money(data.cny_cost) }}</td>
            <td class="num weight">{{ money(translated) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="tabs compact">
      <button type="button" :aria-pressed="view==='calendar'" @click="view='calendar'">营业日 · {{ data.days.length }}</button>
      <button type="button" :aria-pressed="view==='payments'" @click="view='payments'">收款渠道 · {{ data.channels.length }}</button>
    </div>
    <template v-if="view==='calendar'">
      <div class="grid-wrap line" v-if="data.days.length">
        <table class="grid-table">
          <thead><tr>
            <th>营业日</th><th class="num">收 / 退笔数</th><th class="num">销售</th><th class="num">退款</th>
            <th class="num">净额</th><th class="num">当日汇率</th><th class="num">折合人民币</th><th class="num">尾差</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in data.days" :key="r.day">
              <td>
                <span v-if="live">{{ r.day }}</span>
                <button v-else type="button" class="btn-link" @click="$emit('day',r.day)">{{ r.day }}</button>
              </td>
              <td class="num">{{ r.tickets }} / {{ r.credits??r.refund_count }}</td>
              <td class="num">{{ money(r.sales,unit) }}</td><td class="num">{{ money(r.refunds,unit) }}</td>
              <td class="num weight">{{ money(r.net,unit) }}</td><td class="num" :title="r.quote_id">{{ r.exchange_rate }}</td>
              <td class="num">{{ money(r.cny_net) }}</td><td class="num">{{ signedMoney(r.variance,'CNY') }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="gloss" v-else>截止日内没有收退记录。</p>
      <p v-if="unit!=='CNY'" class="gloss">按各营业日牌价逐日折算，合计人民币 {{ money(data.translated_by_day.cny_net) }} 元。</p>
    </template>
    <template v-else>
      <div class="grid-wrap line" v-if="data.channels.length">
        <table class="grid-table">
          <thead><tr>
            <th>收款渠道</th><th class="num">收 / 退笔数</th><th class="num">收取</th><th class="num">找零</th>
            <th class="num">退款</th><th class="num">净收</th><th class="num">期间折合</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in data.channels" :key="r.method">
              <td>{{ payments[r.method]||r.method }}</td>
              <td class="num">{{ r.tenders }} / {{ r.credits }}</td>
              <td class="num">{{ money(r.received,unit) }}</td><td class="num">{{ money(r.change,unit) }}</td>
              <td class="num">{{ money(r.paid_back,unit) }}</td><td class="num weight">{{ money(r.net,unit) }}</td>
              <td class="num">{{ money(r.cny_net) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="gloss" v-else>没有收款渠道记录。</p>
      <p v-if="unit!=='CNY'" class="gloss">按期间汇率分渠道折算，合计人民币 {{ money(channelTotal) }} 元。</p>
    </template>
  </div>
</template>

<style scoped>
.ribbon { background:var(--light); border-radius:8px }
</style>
