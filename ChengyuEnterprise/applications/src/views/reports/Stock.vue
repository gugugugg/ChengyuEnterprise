<script setup lang="ts">
import { ref } from 'vue'
import { Boxes,RefreshCw } from 'lucide-vue-next'
import { depot,depotCurrency } from '@/core/station'
import { useJump } from '@/core/params'
import DepotScope from '@/shared/DepotScope.vue'
import StockValue from './StockValue.vue'
import StockFlow from './StockFlow.vue'
import Expiry from './Expiry.vue'
import StockNetwork from './StockNetwork.vue'
import Fulfillment from './Fulfillment.vue'

const {read}=useJump()
const tab=ref(read('view','balance'))
const serial=ref(0)
const options:Record<string,string>={
  balance:'库存结构',flow:'收发与周转',expiry:'批次效期',fulfillment:'采购履约',network:'分仓比较',
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div>
        <h1>库存报表</h1>
        <p v-if="tab==='network'">以各仓本位币列示</p>
        <p v-else>{{ depot.name }}　·　本币 {{ depotCurrency }}</p>
      </div>
      <div class="actions">
        <DepotScope v-if="tab!=='network'"/>
        <button class="btn" @click="serial++"><RefreshCw :size="16"/>刷新</button>
        <RouterLink class="btn" to="/hq/inventory"><Boxes :size="16"/>库存查询</RouterLink>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button v-for="(label,k) in options" :key="k" :aria-pressed="tab===k" @click="tab=k">{{ label }}</button>
      </div>
      <StockValue v-if="tab==='balance'" :key="serial"/>
      <StockFlow v-if="tab==='flow'" :key="serial"/>
      <Expiry v-if="tab==='expiry'" :key="serial"/>
      <Fulfillment v-if="tab==='fulfillment'" :key="serial"/>
      <StockNetwork v-if="tab==='network'" :key="serial"/>
    </section>
  </main>
</template>
