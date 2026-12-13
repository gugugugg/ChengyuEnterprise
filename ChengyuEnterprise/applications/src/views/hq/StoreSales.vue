<script setup lang="ts">
import { computed } from 'vue'
import { ArrowRight } from 'lucide-vue-next'
import { type Branch,type Network,type Figures,changeText } from '@/core/reports'
import { useRead } from '@/core/lists'
import { money,numeric,percent } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import TrendChart from '@/shared/TrendChart.vue'
import Hours from './Hours.vue'

interface Daily extends Figures {
  date:string
  rate:string
  rate_date:string
  original:{net:number}
}
const props=defineProps<{branch:Branch;network:Network;working:boolean}>()
defineEmits<{close:[];analyse:[]}>()
const {data,loading,error,refresh}=useRead<{rows:Daily[]}>('reports/network/days',()=>({
  from:props.network.from,to:props.network.to,branches:props.branch.store_id,mode:props.network.mode,
}))
const days=computed(()=>data.value?.rows.map(r=>({label:r.date,value:r.net}))||[])
</script>

<template>
  <Modal :title="branch.name" :subtitle="branch.store_id+'　·　'+network.from+' 至 '+network.to" size="lg" drawer @close="$emit('close')">
    <div class="stack-wide">
      <dl class="detail-grid three">
        <div><dt>本币净销售额（{{ branch.currency }}）</dt><dd class="price">{{ money(branch.net,branch.currency,true) }}</dd></div>
        <div><dt>折合人民币</dt><dd>{{ money(branch.cny_net,'CNY',true) }}</dd></div>
        <div><dt>本币增长</dt><dd>{{ changeText(branch.local_growth_bp) }}</dd></div>
        <div><dt>交易笔数</dt><dd>{{ numeric(branch.tickets) }}</dd></div>
        <div><dt>客单价（{{ branch.currency }}）</dt><dd>{{ money(branch.average,branch.currency) }}</dd></div>
        <div><dt>毛利率</dt><dd>{{ percent(branch.margin_bp) }}</dd></div>
      </dl>
      <AsyncState :loading="loading" :error="error" @retry="refresh">
        <div class="stack-tight">
          <h3>营业日销售趋势（人民币）</h3>
          <TrendChart :series="days" label="净销售额" metric="net" :height="192"/>
        </div>
        <details v-if="data?.rows.length">
          <summary>查看每日折算（{{ network.mode==='daily'?'逐日汇率':'期末汇率' }}）</summary>
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr><th>营业日</th><th class="num">{{ branch.currency }} 净销售额</th><th>牌价日</th><th class="num">汇率</th><th class="num">人民币</th></tr></thead>
              <tbody><tr v-for="r in data.rows" :key="r.date">
                <td>{{ r.date }}</td><td class="num">{{ money(r.original.net,branch.currency) }}</td><td>{{ r.rate_date }}</td>
                <td class="num">{{ r.rate }}</td><td class="num">{{ money(r.net) }}</td>
              </tr></tbody>
            </table>
          </div>
        </details>
      </AsyncState>
      <Hours :from="network.from" :to="network.to" :branch="branch.store_id"/>
    </div>
    <template #actions>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button class="btn-primary" :disabled="working" @click="$emit('analyse')">切到本店销售报表<ArrowRight :size="16"/></button>
    </template>
  </Modal>
</template>
