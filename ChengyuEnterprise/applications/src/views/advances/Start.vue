<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowLeftRight } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { figures, type Deal, type Pending } from '@/core/advances'
import { currency, stores, shopId, today } from '@/core/station'
import { money, percent } from '@/core/format'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Refunds from './Refunds.vue'

const emit=defineEmits<{created:[row:Deal];close:[]}>()
const counterpart=ref(stores.value.find(s=>s.currency===currency.value&&s.id!==shopId.value)?.id||'')
const payer=ref(false)
const from=ref(today.value)
const to=ref(today.value)
const rate=ref(1.5)
const title=ref('异店退货清算')
const remarks=ref('')
const selection=ref<string[]>([])
const {perform,working,reason}=useAction()
const parties=computed(()=>({
  origin:payer.value?shopId.value:counterpart.value,
  beneficiary:payer.value?counterpart.value:shopId.value,
}))
const request=computed(()=>({
  ...parties.value,from:from.value,to:to.value,rate_bp:Math.round(rate.value*100),
}))
const {data:offer,loading,error,refresh}=useRead<Pending>('agency/unsettled',current(request))
const chosen=computed(()=>offer.value?.items.filter(r=>selection.value.includes(r.application))||[])
const sum=computed(()=>figures(chosen.value))
watch(offer,paper=>{
  selection.value=paper?.items.map(r=>r.application)||[]
})
function submit() {
  perform(async()=>{
    const doc=await issue<Deal>('agency/agreements',{
      ...request.value,applications:selection.value,title:title.value,remarks:remarks.value,
    })
    notify('清算单已编好',doc.id)
    emit('created',doc)
  },true)
}
</script>

<template>
  <Modal title="编制退货清算单" :subtitle="currency+' · 实付退货清单'" size="xl"
      submit="编制待签单" :disabled="!selection.length||loading" :pending="working" :error="reason"
      @close="emit('close')" @submit="submit">
    <div class="stack">
      <div class="row-between wrap">
        <div class="segments">
          <button type="button" :aria-pressed="!payer" @click="payer=false">本店收款</button>
          <button type="button" :aria-pressed="payer" @click="payer=true">本店拨款</button>
        </div>
        <strong class="row-tight">
          {{shortName(parties.origin)}} 拨付给 {{shortName(parties.beneficiary)}}
          <button type="button" class="btn-icon" aria-label="互换收付" @click="payer=!payer"><ArrowLeftRight :size="17"/></button>
        </strong>
      </div>
      <div class="form-grid">
        <label class="field">
          <span>{{payer?'退货受理店':'原销售店'}}</span>
          <ShopSelect v-model="counterpart" :currency="currency" :except="shopId" label="往来门店" full/>
        </label>
        <label class="field"><span>手续费率（%）</span><input type="number" v-model.number="rate" min="0" step="0.01" required></label>
        <label class="field"><span>实付起日</span><input type="date" v-model="from" required></label>
        <label class="field"><span>实付末日</span><input type="date" v-model="to" :min="from" required></label>
      </div>
      <AsyncState :loading="loading" :error="error" :empty="!offer?.count"
         label="未找到待清算的退款" hint="请检查期间、收付款方向和对方门店。地区收到付款联后可列入清算。" @retry="refresh">
        <template v-if="offer">
          <dl class="paper-band surface">
            <div><dt>实付 · 已选 {{chosen.length}} 笔</dt><dd>{{money(sum.amount,currency,true)}}</dd></div>
            <div><dt>减 · 留存商品</dt><dd>{{money(sum.goods,currency)}}</dd></div>
            <div><dt>加 · 手续费 {{percent(offer.rate_bp)}}</dt><dd>{{money(sum.commission,currency)}}</dd></div>
            <div><dt>应拨金额</dt><dd class="success">{{money(sum.payable,currency,true)}}</dd></div>
          </dl>
          <Refunds :items="offer.items" :unit="currency" selectable v-model="selection"/>
          <div class="form-grid">
            <label class="field"><span>清算标题</span><input v-model.trim="title" required></label>
            <label class="field"><span>备注</span><input v-model.trim="remarks" placeholder="结算约定或交接人"></label>
          </div>
        </template>
      </AsyncState>
    </div>
  </Modal>
</template>
