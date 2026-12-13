<script setup lang="ts">
import { computed, ref } from 'vue'
import { current } from '@/core/district'
import { ages, pairName, states, type Aging, type Position, type Reconciliation } from '@/core/advances'
import { today, currency } from '@/core/station'
import { money, signedMoney } from '@/core/format'
import { useRead } from '@/core/lists'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'

defineEmits<{open:[id:string]}>()
const through=ref(today.value)
const compare=ref(false)
const differences=ref(false)
const bucket=ref('')
const criteria=current(()=>({through:through.value}))
const {data:sum,error,loading,refresh}=useRead<Aging>('agency/aging',criteria)
const check=useRead<Reconciliation>('agency/offset-check',criteria,compare)
const list=computed(()=>sum.value?.items.filter(r=>!bucket.value||r.bucket===bucket.value)||[])
const reconciliation=computed(()=>check.data.value?.items.filter(r=>!differences.value||r.difference)||[])
const balanceFields:Record<keyof Position,string>={payables:'应付',receivables:'应收',in_transit:'银行在途'}
function reload() {
  return Promise.all([refresh(),check.refresh()])
}
defineExpose({reload})
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="!compare" @click="compare=false">未结账龄</button>
      <button :aria-pressed="compare" @click="compare=true">门店和地区核对</button>
    </div>
    截至 <input type="date" v-model="through" aria-label="账龄截止日">
    <button class="btn-link" @click="through=today">本营业日</button>
    <label class="row-tight" v-if="compare"><input type="checkbox" v-model="differences">只看不符</label>
    <select v-else v-model="bucket" aria-label="账龄区间">
      <option value="">全部账龄</option>
      <option v-for="(name,k) in ages" :value="k" :key="k">{{name}}</option>
    </select>
  </div>
  <AsyncState :loading="loading||check.loading.value" :error="error||(compare?check.error.value:'')" @retry="reload">
    <dl class="paper-band" v-if="sum">
      <div v-for="(title,k) of balanceFields" :key="k">
        <dt>地区{{title}} · {{currency}}</dt><dd>{{money(sum[k],currency,true)}}</dd>
        <small v-if="compare&&check.data.value">门店账 {{money(check.data.value.totals[k]||0,currency,true)}}</small>
      </div>
      <div v-if="compare">
        <dt>不一致 / 待送达</dt>
        <dd>{{check.data.value?.totals.disputes||0}}<span>/ {{check.data.value?.totals.pending||0}}</span></dd>
      </div>
    </dl>
    <template v-if="!compare">
      <div class="paper-control" v-if="sum">
        <button class="btn-link" v-for="(name,key) of ages" :key="key" @click="bucket=bucket===key?'':key">
          {{name}} {{money(sum.by_age[key]||0,currency,true)}}
        </button>
      </div>
      <div class="grid-wrap" v-if="list.length">
        <table class="grid-table">
          <thead><tr>
            <th>清算单 / 清算期末</th><th>往来门店</th><th>状态</th><th class="num">账龄</th>
            <th class="num">应拨</th><th class="num">已拨</th><th class="num">已收</th>
            <th class="num">未收</th><th class="num">在途</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in list" :key="r.id">
              <td>
                <button class="stub-number" @click="$emit('open',r.id)">{{r.id}}</button>
                <span class="aux">{{r.through}}</span>
              </td>
              <td class="nowrap">{{pairName(r)}}</td>
              <td><StateTag :terms="states" :value="r.status"/></td>
              <td class="num">{{r.days}} 天</td><td class="num">{{money(r.payable,currency)}}</td>
              <td class="num">{{money(r.remitted,currency)}}</td><td class="num">{{money(r.credited,currency)}}</td>
              <td class="num">{{money(r.open,currency)}}</td><td class="num">{{money(r.in_transit,currency)}}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="pad gloss">当前区间没有未结垫款。</p>
    </template>
    <div class="grid-wrap" v-else-if="reconciliation.length">
      <table class="grid-table">
        <thead><tr>
          <th>清算单</th>
          <template v-for="(label,k) of balanceFields" :key="k">
            <th class="num">{{label}} · 门店</th><th class="num">地区</th><th class="num">相差</th>
          </template>
        </tr></thead>
        <tbody>
          <tr v-for="r in reconciliation" :key="r.id">
            <td>
              <button class="stub-number" @click="$emit('open',r.id)">{{r.id}}</button>
              <span class="aux" :class="{warning:r.difference}">{{r.difference?'不符':'相符'}}</span>
            </td>
            <template v-for="(_,k) of balanceFields" :key="k">
              <td class="num">{{money(r.local[k],currency)}}</td>
              <td class="num">{{money(r.portal[k]||0,currency)}}</td>
              <td class="num" :class="{warning:r.gaps[k]}">{{r.gaps[k]?signedMoney(r.gaps[k],currency):'—'}}</td>
            </template>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-else class="pad gloss">{{differences?'当前没有不符的清算单。':'当前没有待核销的单据。'}}</p>
  </AsyncState>
</template>
