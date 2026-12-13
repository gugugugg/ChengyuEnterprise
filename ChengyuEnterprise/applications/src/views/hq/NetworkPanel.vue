<script setup lang="ts">
import { ref } from 'vue'
import { Download } from 'lucide-vue-next'
import { type Network,type Branch,branchExport,changeText } from '@/core/reports'
import { money,percent,numeric,signedMoney } from '@/core/format'
import { useRead } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

interface Contribution {
  net_change:number
  fx_component:number
  rows:{
    store_id:string
    name:string
    previous:number
    current:number
    volume:number
    price:number
    exchange:number
    change:number
    share_bp:number|null
  }[]
}
const props=defineProps<{network:Network;region:string}>()
defineEmits<{close:[];open:[branch:Branch]}>()
const factors=ref(false)
const {data,loading,error,refresh}=useRead<Contribution>('reports/network/contribution',()=>({
  region:props.region,from:props.network.from,to:props.network.to,
  prior_from:props.network.comparison.from,prior_to:props.network.comparison.to,
}),factors)
</script>

<template>
  <Modal title="门店销售排行" :subtitle="network.from+' 至 '+network.to+'　·　折合人民币'" size="xl" @close="$emit('close')">
    <div class="stack">
      <div class="row-between wrap">
        <div class="segments">
          <button :aria-pressed="!factors" @click="factors=false">销售表现</button>
          <button :aria-pressed="factors" @click="factors=true">增长贡献</button>
        </div>
        <span class="subtle">比较期　{{ network.comparison.from }} 至 {{ network.comparison.to }}</span>
      </div>
      <div class="grid-wrap line" v-if="!factors">
        <table class="grid-table">
          <thead><tr><th>排名</th><th>门店</th><th class="num">本币净销售额</th><th class="num">折合人民币</th><th class="num">增长率</th><th class="num">交易笔数</th><th class="num">毛利率</th><th class="num">占比</th></tr></thead>
          <tbody><tr v-for="r in network.rows" :key="r.store_id">
            <td>{{ r.rank }}</td><td><button class="btn-link" @click="$emit('open',r)">{{ r.name }}</button><span class="aux">{{ r.store_id }} · {{ r.format }}</span></td>
            <td class="num">{{ r.currency }} {{ money(r.net,r.currency) }}</td><td class="num weight">{{ money(r.cny_net) }}</td>
            <td class="num">{{ changeText(r.growth_bp) }}</td><td class="num">{{ numeric(r.tickets) }}</td>
            <td class="num">{{ percent(r.margin_bp) }}</td><td class="num">{{ percent(r.share_bp) }}</td>
          </tr></tbody>
        </table>
      </div>
      <AsyncState v-else :loading="loading" :error="error" @retry="refresh">
        <template v-if="data">
          <div class="row-between wrap"><strong>净销售额变动　{{ signedMoney(data.net_change,'CNY') }}</strong><span>其中汇率变动　{{ signedMoney(data.fx_component,'CNY') }}</span></div>
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr><th>门店</th><th class="num">比较期</th><th class="num">本期</th><th class="num">客流影响</th><th class="num">价格影响</th><th class="num">汇率影响</th><th class="num">净变动</th><th class="num">贡献率</th></tr></thead>
              <tbody><tr v-for="r in data.rows" :key="r.store_id">
                <td>{{ r.name }}</td><td class="num">{{ money(r.previous) }}</td><td class="num">{{ money(r.current) }}</td>
                <td class="num">{{ signedMoney(r.volume,'CNY') }}</td><td class="num">{{ signedMoney(r.price,'CNY') }}</td>
                <td class="num">{{ signedMoney(r.exchange,'CNY') }}</td><td class="num weight">{{ signedMoney(r.change,'CNY') }}</td>
                <td class="num">{{ percent(r.share_bp) }}</td>
              </tr></tbody>
            </table>
          </div>
          <p class="subtle">贡献分析使用逐日折算额。按比较期末牌价分离汇率变动，以交易笔数估算客流影响。</p>
        </template>
      </AsyncState>
    </div>
    <template #actions>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button v-if="!factors" class="btn-primary" @click="branchExport(network)"><Download :size="16"/>导出排行</button>
    </template>
  </Modal>
</template>
