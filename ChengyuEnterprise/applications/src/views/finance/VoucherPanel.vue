<script setup lang="ts">
import { ref,computed } from 'vue'
import { Copy,Printer } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { notify } from '@/core/notices'
import { type VoucherDetail,kindName,originName,voucherStates,printVoucher } from '@/core/finance'
import { storeForm,storeQuery } from '@/core/catalog'
import { money,stamp } from '@/core/format'
import { shopId,storeName } from '@/core/station'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'

const props=defineProps<{id:string;canCopy?:boolean}>()
const emit=defineEmits<{close:[];changed:[];open:[id:string];copy:[row:VoucherDetail]}>()
const {data:r,loading,error,refresh}=useRead<VoucherDetail>(doc('finance/vouchers',props.id),storeQuery)
const action=ref('')
const manual=computed(()=>r.value?.origin==='finance'&&r.value.store_id===shopId.value)
const linked=computed(()=>{
  const key=r.value?.ref
  if (!key) return
  switch(r.value?.kind) {
    case 'sale': return {path:'/hq/orders',query:{id:key}}
    case 'refund': return {path:'/hq/orders',query:{refund:key}}
    case 'expense': case 'expense-payment': return {path:'/hq/expenses',query:{id:key}}
    case 'bank': return {path:'/hq/bank',query:{id:key}}
    case 'offset': return {path:'/hq/vouchers',query:{id:key}}
  }
})
async function complete(memo:string) {
  const result=await post<VoucherDetail>(doc('finance/vouchers',props.id,action.value),{...storeForm(),reason:memo})
  notify(action.value==='post'?'已记账':'已生成冲销凭证',result.id)
  emit('changed')
  if (result.id!==props.id) emit('open',result.id)
  else r.value=result
}
</script>

<template>
  <Modal drawer size="lg" title="记账凭证" :subtitle="id" @close="$emit('close')">
    <AsyncState :error="error" :loading="loading" @retry="refresh">
      <article class="stack-wide" v-if="r">
        <div class="row-between wrap">
          <div class="row-tight"><StateTag :terms="voucherStates" :value="r.status"/><h2>{{ r.memo }}</h2></div>
          <DocRef :code="id"/>
        </div>
        <dl class="detail-grid three">
          <div><dt>营业日</dt><dd>{{ r.business_date }}</dd></div>
          <div><dt>门店</dt><dd>{{ storeName(r.store_id) }}</dd></div>
          <div><dt>币种</dt><dd>{{ r.currency }}</dd></div>
          <div><dt>记账类型</dt><dd>{{ originName(r.origin) }} · {{ kindName(r.kind) }}</dd></div>
          <div><dt>关联单据</dt><dd>
            <DocRef v-if="r.kind==='offset'" link :code="r.ref" @open="emit('open',r.ref!)"/>
            <RouterLink v-else-if="linked" class="btn-link mono" :to="linked">{{ r.ref }}</RouterLink>
            <DocRef v-else :code="r.ref"/>
          </dd></div>
          <div><dt>制单</dt><dd>{{ r.operator }}<span class="aux">{{ stamp(r.created_at) }}</span></dd></div>
          <div v-if="r.reversed_by"><dt>冲销凭证</dt><dd><DocRef :code="r.reversed_by" link @open="emit('open',r.reversed_by!)"/></dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>科目</th><th>摘要</th><th>维度 / 往来</th><th class="num">借方</th><th class="num">贷方</th></tr></thead>
            <tbody><tr v-for="l in r.lines" :key="l.id">
              <td>{{ l.account_name }}<span class="aux mono">{{ l.account }}</span></td><td>{{ l.memo }}</td>
              <td>{{ l.dimension||'—' }}<span class="aux">{{ l.counterpart }}</span></td>
              <td class="num">{{ l.debit?money(l.debit,r.currency):'—' }}</td><td class="num">{{ l.credit?money(l.credit,r.currency):'—' }}</td>
            </tr></tbody>
            <tfoot><tr><td colspan="3">合计</td><td class="num">{{ money(r.total,r.currency) }}</td><td class="num">{{ money(r.total,r.currency) }}</td></tr></tfoot>
          </table>
        </div>
      </article>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <button v-if="manual&&r.status==='posted'" class="btn-link danger" @click="action='reverse'">冲销凭证</button>
        <span class="grow"/>
        <button class="btn" @click="printVoucher(r)"><Printer :size="16"/>打印</button>
        <button class="btn" v-if="canCopy" @click="emit('copy',r)"><Copy :size="15"/>复制录入</button>
        <button class="btn-primary" v-if="manual&&r.status==='draft'" @click="action='post'">复核记账</button>
        <button v-else class="btn" @click="emit('close')">关闭</button>
      </template>
    </template>
  </Modal>
  <Ask v-if="action==='post'" title="凭证记账" submit="确认记账" :subtitle="id" :operation="complete" @close="action=''">
    <p>{{ r!.memo }}　{{ money(r!.total,r!.currency,true) }}</p>
    <p>将记入 {{ r!.business_date }} 的总账。</p>
  </Ask>
  <Ask v-if="action==='reverse'" title="冲销凭证" submit="确认冲销" :subtitle="id" memo="冲销原因" :operation="complete" danger @close="action=''">
    <p>以当前营业日生成反向凭证，原凭证将标记为已冲销。</p>
  </Ask>
</template>
