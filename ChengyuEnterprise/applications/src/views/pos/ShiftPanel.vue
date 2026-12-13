<script setup lang="ts">
import { ref,computed } from 'vue'
import { doc } from '@/core/rpc'
import { useList,useRead } from '@/core/lists'
import { type ShiftReport,type HourSummary,type FloatMove,type CategorySummary,printShift } from '@/core/shifts'
import { money,qty,numeric,stamp,ratio,signedMoney } from '@/core/format'
import { payments } from '@/core/labels'
import { storeQuery } from '@/core/catalog'
import { storeName,storeCurrency,workstation } from '@/core/station'
import DevicePrint from '@/shared/DevicePrint.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'

const props=defineProps<{id:string}>()
defineEmits<{close:[]}>()
const view=ref('drawer')
const {data:r,loading,error,refresh}=useRead<ShiftReport>(doc('shifts',props.id,'summary'),storeQuery)
const unit=computed(()=>storeCurrency(r.value?.store_id))
const moves=useList<FloatMove>('shift/float',()=>({...storeQuery(),shift_id:props.id}),{
  size:10,enabled:()=>view.value==='float',
})
const categories=useRead<CategorySummary[]>(doc('shifts',props.id,'by-department'),storeQuery,()=>view.value==='cat')
const hours=useRead<HourSummary[]>(doc('shifts',props.id,'by-hour'),storeQuery,()=>view.value==='hours')
const max=computed(()=>Math.max(0,...(hours.data.value?.map(r=>r.sales)||[])))
</script>

<template>
  <Modal size="lg" drawer title="收银班报" :subtitle="id" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack-wide" v-if="r">
        <div class="row-between wrap">
          <div>
            <div class="row-tight"><StateTag :value="r.status"/><h2>{{ r.operator }} · {{ storeName(r.store_id) }}</h2></div>
            <p class="gloss">{{ stamp(r.opened_at) }} 至 {{ r.closed_at?stamp(r.closed_at):'现在' }}</p>
          </div>
          <DocRef :code="r.id" label="班次"/>
        </div>
        <dl class="ribbon">
          <div><dt>净销售 · {{ unit }}</dt><dd>{{ money(r.turnover,unit) }}</dd></div>
          <div><dt>销售笔数</dt><dd>{{ numeric(r.tickets) }}</dd></div>
          <div><dt>销售额</dt><dd>{{ money(r.sales,unit) }}</dd></div>
          <div><dt>退款额</dt><dd>{{ money(r.refunds,unit) }}</dd></div>
        </dl>
        <div class="tabs compact">
          <button :aria-pressed="view==='drawer'" @click="view='drawer'">钱箱与收款</button>
          <button :aria-pressed="view==='float'" @click="view='float'">备用金明细</button>
          <button :aria-pressed="view==='cat'" @click="view='cat'">分类销售</button>
          <button :aria-pressed="view==='hours'" @click="view='hours'">分时营业</button>
        </div>
        <template v-if="view==='drawer'">
          <dl class="detail-grid three">
            <div><dt>开班备用金</dt><dd>{{ money(r.opening,unit) }}</dd></div>
            <div><dt>存入</dt><dd>{{ money(r.cash_in,unit) }}</dd></div>
            <div><dt>取出</dt><dd>{{ money(r.cash_out,unit) }}</dd></div>
            <div><dt>现金净收入</dt><dd>{{ money(r.cash_revenue,unit) }}</dd></div>
            <div><dt>钱箱应有</dt><dd>{{ money(r.expected_cash,unit) }}</dd></div>
            <div><dt>实点</dt><dd>{{ money(r.actual_cash,unit) }}</dd></div>
          </dl>
          <div class="notch row-between" v-if="r.actual_cash!==null">
            <span>长短款</span><strong :class="{negative:r.actual_cash!==r.expected_cash}">{{ signedMoney(r.actual_cash-r.expected_cash,unit) }}</strong>
          </div>
          <p v-if="r.note" class="gloss">{{ r.note }}</p>
          <div v-if="r.payments.length" class="grid-wrap line">
            <table class="grid-table">
              <thead><tr><th>收款渠道</th><th class="num">收款笔数</th><th class="num">收取金额</th></tr></thead>
              <tbody><tr v-for="p in r.payments" :key="p.method">
                <td>{{ payments[p.method] }}</td><td class="num">{{ numeric(p.tickets) }}</td><td class="num">{{ money(p.amount,unit) }}</td>
              </tr></tbody>
            </table>
          </div>
          <p v-if="r.payments.length" class="gloss">收取金额按原收款记录汇总，含找零前现金，不扣除退款。</p>
        </template>
        <RecordSet v-if="view==='float'" :source="moves" compact label="没有备用金存取" v-slot="{items}">
          <table class="grid-table">
            <thead><tr><th>流水号</th><th>方向</th><th>事由</th><th>经办人</th><th class="num">金额</th></tr></thead>
            <tbody><tr v-for="m in items" :key="m.id">
              <td><DocRef :code="m.id"/><span class="aux">{{ stamp(m.created_at) }}</span></td>
              <td>{{ m.direction==='in'?'存入':'取出' }}</td><td>{{ m.reason }}<span class="aux">{{ m.receipt }}</span></td>
              <td>{{ m.operator }}</td><td class="num">{{ signedMoney(m.direction==='in'?m.amount:-m.amount,unit) }}</td>
            </tr></tbody>
          </table>
        </RecordSet>
        <AsyncState v-if="view==='cat'" :loading="categories.loading.value" :error="categories.error.value" :empty="!categories.data.value?.length"
          label="该班次暂无销售" @retry="categories.refresh">
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr><th>分类</th><th class="num">行数</th><th class="num">销售数量</th><th class="num">优惠</th><th class="num">销售额</th></tr></thead>
              <tbody><tr v-for="c in categories.data.value" :key="c.category">
                <td>{{ c.category }}</td><td class="num">{{ c.tickets }}</td><td class="num">{{ qty(c.units_milli) }}</td>
                <td class="num">{{ money(c.discount,unit) }}</td><td class="num weight">{{ money(c.net,unit) }}</td>
              </tr></tbody>
            </table>
          </div>
        </AsyncState>
        <AsyncState v-if="view==='hours'" :loading="hours.loading.value" :error="hours.error.value" :empty="!hours.data.value?.length"
          label="该班次暂无销售" @retry="hours.refresh">
          <div v-for="h in hours.data.value" :key="h.hour" class="hour">
            <strong>{{ h.hour }} 时</strong>
            <div class="track"><span :style="{width:ratio(h.sales,max)+'%'}"/></div>
            <span class="num">{{ h.tickets }} 笔</span><span class="num weight">{{ money(h.sales,unit,true) }}</span>
          </div>
        </AsyncState>
      </div>
    </AsyncState>
    <template #actions>
      <RouterLink :to="{path:'/'+workstation.role+'/orders',query:{shift:id}}" class="btn-link">本班小票</RouterLink>
      <span class="grow"/>
      <button class="btn" @click="$emit('close')">关闭</button>
      <DevicePrint v-if="r" template="shift" :id="id" label="打印交班单" @paper="printShift(r)"/>
    </template>
  </Modal>
</template>

<style scoped>
.ribbon { background:var(--light); border-radius:8px }
.hour { display:grid; grid-template-columns:50px 1fr 64px 104px; gap:8px; align-items:center }
.track { background:var(--mist); height:11px; border-radius:4px }
.track span { display:block; height:100%; background:var(--sea); border-radius:inherit }
</style>
