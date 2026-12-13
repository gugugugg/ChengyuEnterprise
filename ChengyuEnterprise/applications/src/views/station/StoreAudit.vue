<script setup lang="ts">
import { computed,ref } from 'vue'
import { today,currency } from '@/core/station'
import { useRead } from '@/core/lists'
import { storeQuery } from '@/core/catalog'
import { copyOperation,type RegionalBalance } from '@/core/exchange'
import { money,numeric,stamp } from '@/core/format'
import { notify } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import Ask from '@/shared/Ask.vue'

const emit=defineEmits<{changed:[]}>()
const date=ref(today.value)
const publishing=ref(false)
const {data,loading,error,refresh}=useRead<RegionalBalance>('sync/compare',()=>({...storeQuery(),date:date.value}),()=>!!date.value)
const totals=computed(()=>data.value?[['门店',data.value.local] as const,['总部',data.value.received] as const]:[])
async function republish() {
  const result=await copyOperation<{queued:number}>('republish',{date:date.value})
  notify('已排入回传队列',result.queued+' 笔小票，请同步发送')
  emit('changed')
}
</script>

<template>
  <div class="tools">
    <label class="field-inline">营业日<input type="date" v-model="date" :max="today"></label>
    <span v-if="data" class="tag" :class="data.balanced?'green':'orange'">{{ data.balanced?'两端一致':'存在差异' }}</span>
    <span class="grow"/><button class="btn" @click="refresh">重新核对</button>
    <button class="btn-primary" @click="publishing=true" :disabled="!data?.local.tickets">整日补传</button>
  </div>
  <AsyncState :error="error" :loading="loading" @retry="refresh">
    <div class="pad stack-wide" v-if="data">
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>账簿</th><th class="num">小票数</th><th class="num">收款</th><th class="num">累计退回</th><th class="num">净收（{{ currency }}）</th></tr></thead>
          <tbody><tr v-for="[label,r] in totals" :key="label">
            <td>{{ label }}</td><td class="num">{{ numeric(r.tickets) }}</td>
            <td class="num">{{ money(r.sales,currency) }}</td><td class="num">{{ money(r.refunds,currency) }}</td>
            <td class="num weight">{{ money(r.sales-r.refunds,currency) }}</td>
          </tr></tbody>
        </table>
      </div>
      <div class="stack-tight" v-if="data.missing.length">
        <h3>总部缺单　{{ data.missing.length }}</h3>
        <div class="grid-wrap line"><table class="grid-table">
          <thead><tr><th>小票号</th><th>时间</th><th class="num">收款</th><th class="num">退回</th></tr></thead>
          <tbody><tr v-for="r in data.missing" :key="r.id">
            <td class="mono">{{ r.id }}</td><td>{{ stamp(r.created_at) }}</td>
            <td class="num">{{ money(r.net,currency) }}</td><td class="num">{{ money(r.refunded,currency) }}</td>
          </tr></tbody>
        </table></div>
      </div>
      <div class="stack-tight" v-if="data.differences.length">
        <h3>金额或状态不一致　{{ data.differences.length }}</h3>
        <div class="grid-wrap line"><table class="grid-table">
          <thead><tr><th>小票号</th><th class="num">门店收款</th><th class="num">总部收款</th><th class="num">门店退回</th><th class="num">总部退回</th></tr></thead>
          <tbody><tr v-for="r in data.differences" :key="r.id">
            <td class="mono">{{ r.id }}</td><td class="num">{{ money(r.shop_net,currency) }}</td>
            <td class="num">{{ money(r.hq_net,currency) }}</td><td class="num">{{ money(r.shop_refunds,currency) }}</td>
            <td class="num">{{ money(r.hq_refunds,currency) }}</td>
          </tr></tbody>
        </table></div>
      </div>
    </div>
  </AsyncState>
  <Ask v-if="publishing" title="整日补传" :subtitle="date" submit="重新排队" :operation="republish" @close="publishing=false">
    <p>将门店当日全部 {{ data?.local.tickets }} 笔小票重新加入发送队列，包括已收到回执的小票。</p>
  </Ask>
</template>
