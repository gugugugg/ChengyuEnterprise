<script setup lang="ts">
import { computed,ref } from 'vue'
import { ChartNoAxesCombined } from 'lucide-vue-next'
import { doc,post,type Query } from '@/core/rpc'
import { qty,dayLabel,ratio,money,percent } from '@/core/format'
import { useAction } from '@/core/notices'
import { useRead } from '@/core/lists'
import { depotCurrency } from '@/core/station'
import { methods,type PlanningDetail,type Scenario } from './planning'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{sku:string;criteria:Query}>()
defineEmits<{close:[];method:[name:string]}>()
const {data,error,loading,refresh}=useRead<PlanningDetail>(doc('planning/demand',props.sku),props.criteria)
const model=computed(()=>data.value?.planning)
const {working,reason,perform}=useAction()
const tab=ref('facts')
const hover=ref(-1)
const options=ref<Scenario[]>()
const past=computed(()=>model.value?.history||[])
const future=computed(()=>model.value?.calendar||[])
const series=computed(()=>[
  ...past.value.map(h=>({date:h.date,value:h.sold||0,forecast:false,valid:h.included})),
  ...future.value.map(h=>({date:h.date,value:h.seasonal,forecast:true,valid:true})),
])
const active=computed(()=>series.value[hover.value]||series.value[past.value.length])
const peak=computed(()=>Math.max(0,...series.value.map(h=>h.value)))
function simulate() {
  perform(async()=>{
    const x=await post<{alternatives:Scenario[]}>('planning/simulate',{...props.criteria,sku:props.sku})
    options.value=x.alternatives
    tab.value='comparison'
  },true)
}
</script>

<template>
  <Modal :title="data?.name||sku" :subtitle="sku+'　·　'+(data?.supplier_name||'需求测算')" size="lg" :error="reason" @close="$emit('close')">
    <template #extra>
      <button class="btn" :disabled="working||!data" @click="simulate"><ChartNoAxesCombined :size="15"/>方法对比</button>
    </template>
    <AsyncState :error="error" :loading="loading" @retry="refresh">
      <div class="stack-wide" v-if="data&&model">
        <dl class="detail-grid three">
          <div><dt>建议量</dt><dd class="price">{{ qty(data.advice_milli) }} {{ data.unit }}</dd></div>
          <div><dt>补货缺口</dt><dd>{{ qty(Math.max(0,data.difference_milli)) }} {{ data.unit }}</dd></div>
          <div><dt>预计到货</dt><dd>{{ data.delivery }}</dd></div>
        </dl>
        <div class="row-between wrap">
          <div class="segments">
            <button :aria-pressed="tab==='facts'" @click="tab='facts'">测算明细</button>
            <button :aria-pressed="tab==='curve'" @click="tab='curve'">每日用量</button>
            <button v-if="options" :aria-pressed="tab==='comparison'" @click="tab='comparison'">方法对比</button>
          </div>
          <span class="subtle">{{ methods[data.policy.method] }} · {{ data.policy.history_days }} 天历史</span>
        </div>
        <template v-if="tab==='facts'">
          <div class="grid-wrap line"><table class="grid-table">
            <thead><tr><th>需求构成</th><th class="num">数量</th><th>供给构成</th><th class="num">数量</th></tr></thead>
            <tbody>
              <tr><td>交期需求 · {{ data.policy.lead_days }} 天</td><td class="num">{{ qty(model.lead_need) }}</td>
                <td>账面量</td><td class="num">{{ qty(data.on_hand_milli) }}</td></tr>
              <tr><td>复核间隔 · {{ data.policy.review_days }} 天</td><td class="num">{{ qty(model.cycle_need) }}</td>
                <td>预留与冻结</td><td class="num">{{ qty(data.reserved_milli+data.blocked_milli) }}</td></tr>
              <tr><td>保障量</td><td class="num">{{ qty(model.safety) }}</td>
                <td>可用</td><td class="num">{{ qty(data.available_milli) }}</td></tr>
              <tr><td>陈列基数</td><td class="num">{{ qty(model.presentation) }}</td>
                <td>预计到货量</td><td class="num">{{ qty(data.on_order_milli) }}</td></tr>
              <tr class="weight"><td>目标量</td><td class="num">{{ qty(data.need_milli) }}</td>
                <td>预计可用</td><td class="num">{{ qty(data.coverage_milli) }}</td></tr>
            </tbody>
          </table></div>
          <dl class="detail-grid three">
            <div><dt>每件规格</dt><dd>{{ qty(data.policy.pack_milli) }} {{ data.unit }}</dd></div>
            <div><dt>季节系数</dt><dd>{{ percent(data.policy.season_bp) }}</dd></div>
            <div><dt>预计金额</dt><dd>{{ money(data.amount,depotCurrency,true) }}</dd></div>
            <div><dt>无销量天数</dt><dd>{{ model.zero_days }}</dd></div>
            <div><dt>剔除天数</dt><dd>{{ model.missing_days }}</dd></div>
            <div><dt>可销天数</dt><dd>{{ data.due_days }}</dd></div>
          </dl>
          <p class="subtle" v-if="data.source.length">供货策略　{{ data.source.map(s=>s.title).join(' · ') }}</p>
        </template>
        <template v-else-if="tab==='curve'">
          <div class="row-between wrap">
            <span><i/> 历史销量　<i class="future"/> 预测用量</span>
            <strong v-if="active">{{ active.date }} {{ dayLabel(active.date) }}　{{ active.valid?qty(active.value)+' '+data.unit:'不计' }}</strong>
          </div>
          <div class="bars">
            <button type="button" v-for="(r,i) in series" :key="r.date" @focus="hover=i" @pointerenter="hover=i"
              :class="{future:r.forecast,off:!r.valid}" :title="r.date+' '+qty(r.value)">
              <b :style="{height:Math.max(1,ratio(r.value,peak))+'%'}"/>
            </button>
          </div>
          <div class="row-between subtle"><span>{{ past[0]?.date }}</span><span>{{ data.as_of }} 起预测</span><span>{{ future.at(-1)?.date }}</span></div>
          <div class="grid-wrap line"><table class="grid-table">
            <thead><tr><th>预计日期</th><th class="num">基准需求</th><th class="num">季节调整</th><th class="num">已订到货</th><th class="num">累计用量</th></tr></thead>
            <tbody><tr v-for="r in future" :key="r.date">
              <td>{{ r.date }}　{{ dayLabel(r.date) }}</td><td class="num">{{ qty(r.baseline) }}</td><td class="num">{{ qty(r.seasonal) }}</td>
              <td class="num">{{ qty(r.inbound) }}</td><td class="num">{{ qty(r.running) }}</td>
            </tr></tbody>
          </table></div>
        </template>
        <template v-else>
          <div class="grid-wrap line"><table class="grid-table">
            <thead><tr><th>测算方法</th><th class="num">保障量</th><th class="num">目标量</th><th class="num">建议量</th><th class="num">预计金额</th><th></th></tr></thead>
            <tbody><tr v-for="s in options" :key="s.method">
              <td>{{ s.name }}</td><td class="num">{{ qty(s.safety) }}</td><td class="num">{{ qty(s.need_milli) }}</td>
              <td class="num weight">{{ qty(s.advice_milli) }}</td><td class="num">{{ money(s.amount,depotCurrency) }}</td>
              <td><button class="btn-link" @click="$emit('method',s.method)">应用到本次测算</button></td>
            </tr></tbody>
          </table></div>
          <p class="subtle">变更口径将重新测算当前筛选范围内的商品，勾选结果随之清空。</p>
        </template>
      </div>
    </AsyncState>
  </Modal>
</template>

<style scoped>
.bars { display:flex; height:114px; gap:2px; border-bottom:1px solid var(--field); overflow-x:auto }
.bars button { flex:1; min-width:5px; display:flex; align-items:flex-end }
.bars b { width:100%; min-height:2px; background:var(--sea); border-radius:2px 2px 0 0 }
.bars button:hover,.bars button:focus { background:var(--foam) }
i { display:inline-block; width:9px; height:9px; background:var(--sea); border-radius:2px }
.bars .future b,i.future { background:#cc8639 }
.bars .off b { background:var(--rule) }
</style>
