<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { Download,ListChecks } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import { storeForm,storeQuery } from '@/core/catalog'
import { useAction,notify } from '@/core/notices'
import { money,numeric,stamp } from '@/core/format'
import { type SettlementRecord,type SettlementLine,bankChannels,statementStates,matchStates,exportRecord } from '@/core/bank'
import Ask from '@/shared/Ask.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import Pager from '@/shared/Pager.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{changed:[];close:[]}>()
const {data:r,loading,error,refresh}=useRead<SettlementRecord>(doc('finance/statements',props.id),storeQuery)
const action=ref('')
const selected=shallowRef<SettlementLine>()
const only=ref(false)
const mutable=computed(()=>['loaded','review'].includes(r.value?.status||''))
const pending=(x:SettlementLine)=>!['accepted','matched'].includes(x.match_type)
const {working,perform,reason}=useAction()
const {page,size,count,portion}=useRows(()=>r.value?.lines.filter(x=>!only.value||pending(x))||[],15)
function select(line:SettlementLine) {
  selected.value=line
  action.value='resolve'
}
async function update(key:string,note?:string) {
  r.value=await post<SettlementRecord>(doc('finance/statements',props.id,key),{
    ...storeForm(),position:key==='resolve'?selected.value?.position:undefined,reason:note,
  })
  emit('changed')
  if (key==='match') notify('自动匹配完成','待处理 '+r.value.pending+' 笔')
  if (key==='cancel') notify('已撤销对账单',props.id)
  if (key==='confirm') notify('到账登记成功',r.value.voucher)
  if (!r.value.pending) only.value=false
}
function apply(note:string) {
  return update(action.value,note)
}
</script>

<template>
  <Modal title="渠道对账单" :subtitle="id" size="xl" drawer :pending="working" :error="reason" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack-wide" v-if="r">
        <header class="row-between wrap">
          <div><h2>{{ bankChannels[r.method] }} · {{ r.batch }}</h2><p class="gloss">{{ r.start_date }} 至 {{ r.end_date }}</p></div>
          <StateTag :terms="statementStates" :value="r.status"/>
        </header>
        <dl class="ribbon">
          <div><dt>净到账 · {{ r.currency }}</dt><dd>{{ money(r.received,r.currency,true) }}</dd></div>
          <div><dt>总金额</dt><dd>{{ money(r.amount,r.currency) }}</dd></div>
          <div><dt>手续费</dt><dd>{{ money(r.fees,r.currency) }}</dd></div>
          <div><dt>已匹配差额</dt><dd>{{ money(r.variance,r.currency) }}</dd></div>
          <div><dt>待处理</dt><dd>{{ numeric(r.pending) }}</dd></div>
        </dl>
        <div class="row-between wrap">
          <p class="gloss">{{ r.source }}　·　{{ r.operator }}　·　{{ stamp(r.created_at) }}</p>
          <button v-if="r.status==='loaded'" class="btn-primary" :disabled="working" @click="perform(()=>update('match'),true)">
            <ListChecks :size="16"/>自动匹配
          </button>
          <label class="option" v-if="r.status==='review'"><input type="checkbox" v-model="only" @change="page=1">仅待处理明细</label>
        </div>
        <div class="surface">
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr>
                <th>行</th><th>渠道流水 / 小票</th><th>匹配结果</th><th class="num">交易额</th>
                <th class="num">手续费</th><th class="num">账面金额</th><th class="num">差异</th><th>处理</th>
              </tr></thead>
              <tbody><tr v-for="x in portion" :key="x.position">
                <td>{{ x.position }}</td>
                <td><DocRef :code="x.reference"/><span class="aux">{{ x.order_id }}</span></td>
                <td>
                  <StateTag :terms="matchStates" :value="x.match_type"/>
                  <div v-if="x.matched_ticket">
                    <RouterLink class="btn-link mono" :to="{path:'/hq/orders',query:{id:x.matched_ticket}}">{{ x.matched_ticket }}</RouterLink>
                  </div>
                </td>
                <td class="num">{{ money(x.amount,r.currency) }}</td><td class="num">{{ money(x.fee,r.currency) }}</td>
                <td class="num">{{ money(x.expected,r.currency) }}</td><td class="num" :class="{negative:x.variance}">{{ money(x.variance,r.currency) }}</td>
                <td>
                  <button v-if="pending(x)&&r.status==='review'" class="btn-link" @click="select(x)">确认差异</button>
                  <span class="gloss" v-else>{{ x.reason||'—' }}</span>
                </td>
              </tr></tbody>
            </table>
          </div>
          <Pager v-model="page" v-model:size="size" :total="count" compact/>
        </div>
        <RouterLink v-if="r.status==='settled'" class="btn-link" :to="{path:'/hq/vouchers',query:{q:id}}">查看到账凭证</RouterLink>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn-link danger" v-if="mutable" :disabled="working" @click="action='cancel'">撤销批次</button>
      <span class="grow"/>
      <button class="btn" v-if="r" @click="exportRecord(r)"><Download :size="15"/>导出核对结果</button>
      <button class="btn" v-if="r?.status==='review'" :disabled="working" @click="action='match'">重新匹配</button>
      <button class="btn-primary" v-if="r?.status==='review'" :disabled="!!r.pending||working" @click="action='confirm'">登记到账</button>
      <button class="btn" v-else @click="emit('close')">关闭</button>
    </template>
  </Modal>
  <Ask v-if="action==='resolve'&&selected" title="确认本行差异" :subtitle="id+' · 第 '+selected.position+' 行'" submit="认领差异"
    memo="差异说明" :operation="apply" @close="action=''">
    <p>回单 {{ money(selected.amount,r!.currency,true) }}，账面 {{ money(selected.expected,r!.currency,true) }}。</p>
  </Ask>
  <Ask v-if="action==='confirm'" title="登记到账" :subtitle="id" submit="确认到账" :operation="apply" @close="action=''">
    <p>入账银行存款 {{ money(r!.received,r!.currency,true) }}，手续费 {{ money(r!.fees,r!.currency,true) }}。</p>
  </Ask>
  <Ask v-if="action==='cancel'" title="撤销批次" :subtitle="id" submit="确认撤销" danger :operation="apply" @close="action=''">
    <p>撤销后该批次可以重新装入。</p>
  </Ask>
  <Ask v-if="action==='match'" title="重新匹配" :subtitle="id" submit="开始匹配" :operation="apply" @close="action=''">
    <p>将按当前收款记录重新核对，包括已经认领差异的明细。</p>
  </Ask>
</template>

<style scoped>
.ribbon { background:var(--light); border-radius:8px }
</style>
