<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, Download as DownloadIcon } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { saveSheet } from '@/core/export'
import { depot, depotCurrency, today } from '@/core/station'
import { money, qty, ratio } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import { type Stock, type Replenishment, depotQuery, valuation, purchasingRoute } from './stock'

const props = defineProps<{stock:Stock}>()
const lead = ref(3)
const cycle = ref(7)
const horizon = ref(14)
const {data:plan, loading, error,refresh} = useRead<Replenishment>('stock/replenish', () => ({
  ...depotQuery(), sku:props.stock.sku, history:horizon.value,
  lead_days:lead.value, review_days:cycle.value,
}))
const sales = computed(() => plan.value?.sales || [])
const total = computed(() => sales.value.reduce((sum,n) => sum+n,0))
const average = computed(() => Math.round(total.value/horizon.value))
const days = computed(() => average.value ? Math.floor(props.stock.available_milli/average.value) : null)
const bars = computed(() => {
  const max = Math.max(0,...sales.value)
  return (plan.value?.dates || []).map((date,i) => ({
    date, count:sales.value[i], height:ratio(sales.value[i],max),
  }))
})
const order = computed(() => ({
  path: purchasingRoute(),
  query: {new:1, sku:props.stock.sku, amount:plan.value?.suggestion_milli || props.stock.sale_pack * 1000}
}))

function download() {
  const item = props.stock
  const data = plan.value!
  saveSheet('补货测算_'+item.sku+'_'+today.value, ['仓库','货号','商品','单位','日期','销售数量','可用库存','在订','建议补货','最小包装'], bars.value.map(bar => [
    depot.value.name,item.sku,item.name,item.unit,bar.date,bar.count/1000,item.available_milli/1000,
    data.incoming_milli/1000, data.suggestion_milli/1000, data.pack_size,
  ]))
}
</script>

<template>
  <div class="stack-wide">
    <div class="form-grid three">
      <label class="field">
        <span>销量样本</span>
        <select v-model="horizon">
          <option v-for="n in [7,14,28,60]" :key="n" :value="n">近 {{ n }} 天</option>
        </select>
      </label>
      <label class="field">
        <span>到货提前期</span>
        <select v-model="lead">
          <option v-for="d in [1,2,3,5,7,10,14,21,30]" :key="d" :value="d">{{ d }} 天</option>
        </select>
      </label>
      <label class="field">
        <span>复核间隔</span>
        <select v-model="cycle">
          <option v-for="d in [1,3,5,7,14,21,28,30]" :key="d" :value="d">{{ d }} 天</option>
        </select>
      </label>
    </div>

    <AsyncState :loading="loading" :error="error" @retry="refresh" inline>
      <template v-if="plan">
        <div class="forecast">
          <div class="row-between wrap">
            <div>
              <span class="subtle">建议补货</span>
              <p><b class="price-big">{{ qty(plan.suggestion_milli) }}</b> {{ stock.unit }}</p>
            </div>
            <div>
              <span class="subtle">预计采购成本</span>
              <p class="price">{{ money(valuation(plan.suggestion_milli,stock.cost),depotCurrency,true) }}</p>
            </div>
            <RouterLink class="btn-primary btn-small" :to="order">
              {{ plan.suggestion_milli ? '按建议订货' : '手工订货' }}<ArrowRight :size="15"/>
            </RouterLink>
          </div>
          <p class="gloss">每包装 {{ plan.pack_size }} {{ stock.unit }}，已计入在订量 {{ qty(plan.incoming_milli) }} {{ stock.unit }}。</p>
        </div>
        <div class="row-between wrap">
          <h3>日销量 · {{ stock.unit }}</h3>
          <button class="btn-link" @click="download"><DownloadIcon :size="14"/>导出测算</button>
        </div>
        <div class="velocity">
          <span v-if="!total" class="subtle">样本期内暂无销售出库</span>
          <div
            v-for="bar in bars" :key="bar.date" class="day"
            :title="bar.date+' · '+qty(bar.count)+stock.unit"
          >
            <div :style="{height:bar.height+'%'}"/>
          </div>
        </div>
        <div class="row-between gloss">
          <span>{{ bars[0]?.date }}</span>
          <span>{{ bars.at(-1)?.date }}</span>
        </div>
        <dl class="detail-grid three">
          <div><dt>累计销量</dt><dd>{{ qty(total) }} {{ stock.unit }}</dd></div>
          <div><dt>日均销量</dt><dd>{{ qty(average) }} {{ stock.unit }}</dd></div>
          <div><dt>预计可销</dt><dd>{{ days===null?'—':days+' 天' }}</dd></div>
        </dl>
      </template>
    </AsyncState>
  </div>
</template>

<style scoped>
.forecast {
  border-radius: 9px;
  padding: 16px 20px;
  background: var(--mist);
}
.forecast .gloss { margin-top: 8px }
.velocity {
  display: flex;
  align-items: end;
  justify-content: center;
  border-bottom: 1px solid var(--line);
  background: repeating-linear-gradient(to bottom, var(--rule) 0 1px, transparent 1px 34px);
  height: 102px;
  position: relative;
}
.velocity .subtle {
  position: absolute;
  align-self: center;
  font-size: 13px;
  padding: 6px;
  background: white;
}
.day { flex: 1; display: flex; justify-content: center; align-items: end; height: 100% }
.day div { width: min(70%,30px); background: #32928f; border-radius: 3px 3px 0 0 }
.day:hover div { background: var(--port) }
.velocity + div { margin-top: -12px }
</style>
