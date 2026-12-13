<script setup lang="ts">
import { computed,ref } from 'vue'
import { ClipboardCheck,RotateCw } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { post } from '@/core/rpc'
import { operator } from '@/core/station'
import { useAction,notify } from '@/core/notices'
import { useRows } from '@/core/slice'
import { type Currency,numeric,money,qty,stamp,percent } from '@/core/format'
import { type Plan,planDoc } from './planning'
import { orderStates } from './purchase'
import { transferStates } from '../stock/outbound'
import PurchaseCard from './PurchaseCard.vue'
import TransferCard from '../stock/TransferCard.vue'
import StateTag from '@/shared/StateTag.vue'
import Pager from '@/shared/Pager.vue'
import Ask from '@/shared/Ask.vue'
import AsyncState from '@/shared/AsyncState.vue'

interface Progress {
  references:{
    id:string
    reference:string
    kind:string
    status:string
    state:string
    expected:number
    value:number
    currency:Currency
    received_at:string|null
    fill_bp:number|null
  }[]
  rows:{
    sku:string
    unit:string
    name:string
    position:number
    quantities:{planned:number;net:number;transit:number;shortage:number;unissued:number}
    references:string[]
    fill_bp:number|null
  }[]
  closed_documents:number
  pending_documents:number
  difference:number
  fill_bp:number|null
  totals:{shortage:number;outstanding:number;net:number;transit:number}
}
const props=defineProps<{plan:Plan}>()
const emit=defineEmits<{open:[id:string];changed:[]}>()
const {data,loading,error,refresh}=useRead<Progress>(planDoc(props.plan,'progress'))
const {working,perform,reason}=useAction()
const scope=ref('')
const action=ref('')
const purchase=ref('')
const transfer=ref('')
const rows=computed(()=>(data.value?.rows||[]).filter(r=>!scope.value||r.quantities.shortage))
const {portion,size,page,count}=useRows(rows)
const {portion:papers,size:batch,page:part,count:total}=useRows(()=>data.value?.references||[])
function reconcile() {
  perform(async()=>{
    data.value=await post<Progress>(planDoc(props.plan,'reconcile'),{operator:operator.value})
    notify('已登记收货进度')
  },true)
}
async function finish(memo:string) {
  await post(planDoc(props.plan,'finish'),{operator:operator.value,reason:memo})
  emit('changed')
}
async function reorder() {
  const next=await post<Plan>(planDoc(props.plan,'reorder'),{operator:operator.value})
  emit('open',next.id)
}
</script>

<template>
  <AsyncState :loading="loading" :error="error" @retry="refresh">
    <div class="stack" v-if="data">
      <div class="row-between wrap">
        <span>已结束 {{ numeric(data.closed_documents) }} 单　·　待处理 {{ numeric(data.pending_documents) }} 单</span>
        <div class="actions">
          <button class="btn" :disabled="working" @click="reconcile"><RotateCw :size="15"/>核对进度</button>
          <button class="btn" v-if="data.totals.shortage" @click="action='reorder'">差额追补</button>
          <button v-if="plan.stage!=='finished'" class="btn-primary" :disabled="!!data.pending_documents" @click="action='finish'">
            <ClipboardCheck :size="16"/>办结计划
          </button>
        </div>
      </div>
      <p v-if="reason" class="warning">{{ reason }}</p>
      <div class="grid-wrap line"><table class="grid-table">
        <thead><tr><th>执行单据</th><th>状态</th><th>接收时间</th><th class="num">原订金额</th><th class="num">净收金额</th><th class="num">满足率</th></tr></thead>
        <tbody><tr v-for="r in papers" :key="r.id">
          <td><button class="btn-link mono" @click="r.kind==='transfer'?transfer=r.reference:purchase=r.reference">{{ r.reference }}</button></td>
          <td><StateTag :value="r.status" :terms="r.kind==='transfer'?transferStates:orderStates"/></td>
          <td>{{ stamp(r.received_at) }}</td><td class="num">{{ money(r.expected,r.currency) }} {{ r.currency }}</td>
          <td class="num">{{ money(r.value,r.currency) }}</td><td class="num">{{ percent(r.fill_bp) }}</td>
        </tr></tbody>
      </table></div>
      <Pager v-if="total>batch" v-model="part" v-model:size="batch" :total="total"/>
      <div class="row-between wrap">
        <h3>商品满足率　{{ percent(data.fill_bp) }}</h3>
        <label class="option"><input type="checkbox" v-model="scope" true-value="short" false-value="">只看缺口</label>
      </div>
      <div class="grid-wrap line"><table class="grid-table">
        <thead><tr><th>商品</th><th class="num">计划</th><th class="num">未发</th><th class="num">在途</th>
          <th class="num">净收</th><th class="num">缺口</th><th class="num">满足率</th></tr></thead>
        <tbody><tr v-for="r in portion" :key="r.position">
          <td>{{ r.name }}<span class="aux mono">{{ r.sku }}</span></td><td class="num">{{ qty(r.quantities.planned) }} {{ r.unit }}</td>
          <td class="num">{{ qty(r.quantities.unissued) }}</td><td class="num">{{ qty(r.quantities.transit||0) }}</td>
          <td class="num">{{ qty(r.quantities.net||0) }}</td><td class="num" :class="{warning:r.quantities.shortage}">{{ qty(r.quantities.shortage) }}</td>
          <td class="num">{{ percent(r.fill_bp) }}</td>
        </tr></tbody>
      </table></div>
      <Pager v-model="page" v-model:size="size" :total="count"/>
      <Ask v-if="action==='finish'" title="办结补货计划" submit="确认办结" :memo="data.totals.outstanding?'差额处理说明':undefined" :operation="finish" @close="action=''">
        <p>本次净收 {{ qty(data.totals.net||0) }}，差额 {{ qty(data.totals.outstanding) }}。办结后不能继续下发。</p>
      </Ask>
      <Ask v-if="action==='reorder'" title="按未满足量生成计划" submit="生成追补计划" :operation="reorder" @close="action=''">
        <p>扣除在途后，需追补 {{ qty(data.totals.shortage) }}。生成新计划后可继续调整。</p>
      </Ask>
      <PurchaseCard v-if="purchase" :id="purchase" @changed="refresh" @close="purchase=''"/>
      <TransferCard v-if="transfer" :id="transfer" @changed="refresh" @close="transfer=''"/>
    </div>
  </AsyncState>
</template>
