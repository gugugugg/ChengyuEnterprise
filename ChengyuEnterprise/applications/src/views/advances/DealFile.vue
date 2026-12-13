<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowLeftRight, BookOpenCheck, CheckCircle2, Circle, CloudUpload } from 'lucide-vue-next'
import { chooseDepot, chooseShop, shop, shopId, online, today } from '@/core/station'
import { current, issue, shortName } from '@/core/district'
import { titles, states, sides, routines, decisions, pairName,
  type Decision, type Step, type Plan, type Agreement, type Registered } from '@/core/advances'
import { serialStates } from '@/core/aftercare'
import { money, stamp, percent } from '@/core/format'
import { useJump } from '@/core/params'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Refunds from './Refunds.vue'
import PlanRows from './PlanRows.vue'

const props=defineProps<{code:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const jump=useJump()
const {perform,working,reason}=useAction()
const base=computed(()=>'agency/agreements/'+props.code)
const {data:row,loading,error,refresh}=useRead<Agreement>(base,current())
const plan=useRead<Plan>(()=>base.value+'/plan',current())
const sign=ref<Decision>()
const tab=ref('books')
const action=ref<Step>()
const deferred=ref(false)
const selected=ref<Step>('obligation')
const memo=ref('')
const items=computed(()=>routines.map(kind=>{
  const voucher=row.value?.local.find(v=>v.kind===kind)
  const regional=row.value?.postings.find(p=>p.journal_type===kind)
  const office=row.value?.[sides[kind]]||''
  const option=row.value?.options.find(s=>s.code===kind)
  return {kind,office,voucher,regional,available:!!option}
}))
const available=computed(()=>items.value.filter(t=>t.available))
const preview=computed(()=>plan.data.value?.steps.find(s=>s.kind===(action.value||selected.value)))
const others=computed(()=>row.value?[row.value.origin,row.value.beneficiary].filter(k=>k!==shopId.value):[])
function reload() {
  emit('changed')
  return Promise.all([refresh(),plan.refresh()])
}
function submit(remarks:string) {
  perform(async()=>{
    await issue(base.value+'/sign',{status:sign.value,remarks})
    notify('签批完成',states[sign.value!][0])
    sign.value=undefined
    await reload()
  },true)
}
function choose(kind:Step) {
  reason.value=''
  action.value=selected.value=kind
  deferred.value=false
  memo.value=plan.data.value?.steps.find(s=>s.kind===kind)?.title||titles[kind]
}
function book() {
  perform(async()=>{
    const result=await issue<Registered>(base.value+'/book',{kind:action.value,memo:memo.value,defer:deferred.value})
    notify(titles[result.kind]+'已记账',result.voucher+' · '+(serialStates[result.status]?.[0]||result.status))
    action.value=undefined
    await reload()
  },true)
}
function send(id:string) {
  perform(async()=>{
    const packet=await issue<{status:string;comments?:string}>('agency/mail/'+id+'/deliver')
    if (packet.status==='sent') notify('记账凭证已递送')
    else notify('本次递送未完成',packet.comments,'notice')
    await reload()
  })
}
function change(id:string) {
  perform(async()=>{
    await jump.move('/hq/advances',{id:props.code})
    await chooseShop(id)
    chooseDepot(shop.value.warehouse_id)
  })
}
</script>

<template>
  <Modal title="垫款清算单" :subtitle="code+' · '+shortName(shopId)+'财务室'" size="xl" drawer @close="emit('close')">
    <AsyncState :error="error" :loading="loading&&!row" @retry="refresh">
      <div v-if="row" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="row.status" :terms="states"/><strong>{{pairName(row)}}</strong>
          </div>
          <span class="gloss">{{row.title}}　{{row.start_date}} 至 {{row.through}}</span>
        </div>
        <dl class="paper-band surface">
          <div><dt>垫付退款 · {{row.items.length}} 笔</dt><dd>{{money(row.amount,row.currency,true)}}</dd></div>
          <div><dt>留存商品成本</dt><dd>{{money(row.goods,row.currency)}}</dd></div>
          <div><dt>手续费 · {{percent(row.daily_rate)}}</dt><dd>{{money(row.commission,row.currency)}}</dd></div>
          <div><dt>应拨</dt><dd class="success">{{money(row.payable,row.currency,true)}}</dd></div>
        </dl>
        <div class="row-between wrap">
          <span>{{row.maker}} 制单 · {{stamp(row.opened)}}</span>
          <span v-if="row.approved_by">{{row.approved_by}} 签批 · {{stamp(row.approved_at)}}</span>
        </div>
        <p v-if="row.remarks" class="attention-line">{{row.remarks}}</p>
        <nav class="tabs">
          <button :aria-pressed="tab==='books'" @click="tab='books'">双方记账</button>
          <button :aria-pressed="tab==='payments'" @click="tab='payments'">退款清单</button>
          <button :aria-pressed="tab==='plan'" @click="tab='plan'">分录预览</button>
        </nav>
        <template v-if="tab==='books'">
          <p class="gloss">先由各店确认往来，再登记银行实收与拨款。地区收到四张凭证后销账。</p>
          <section class="surface">
            <div class="body-line" v-for="step in items" :key="step.kind">
              <div class="row-tight">
                <CheckCircle2 v-if="step.regional" class="success" :size="19"/>
                <Circle v-else :size="19" class="gloss"/>
                <div>
                  <strong>{{titles[step.kind]}}</strong>
                  <span class="aux">{{shortName(step.office)}}{{step.office===shopId?' · 本店':''}}</span>
                </div>
              </div>
              <div class="posting" v-if="step.regional">
                <span class="mono">{{step.regional.reference}}</span>
                <small class="aux">{{step.regional.operator}} · {{step.regional.business_day}}</small>
              </div>
              <div class="posting" v-else-if="step.voucher">
                <span class="mono">{{step.voucher.voucher}}</span><small class="aux">{{step.voucher.comments||'凭证已记，待传地区'}}</small>
              </div>
              <span v-else class="gloss">{{step.available?'本店可办':'待办理'}}</span>
              <div class="actions">
                <button class="btn-link" @click="selected=step.kind;tab='plan'">查分录</button>
                <button v-if="step.available" class="btn btn-small" :disabled="working||!plan.data.value" @click="choose(step.kind)">
                  <BookOpenCheck :size="15"/>记账
                </button>
                <button v-else-if="step.voucher&&!step.regional&&step.office===shopId" class="btn btn-small"
                    :disabled="!online||working" @click="send(step.voucher.post)">
                  <CloudUpload :size="15"/>补送
                </button>
                <StateTag v-else-if="step.regional" value="sent" :terms="serialStates"/>
              </div>
            </div>
          </section>
          <p class="attention-line warn" v-if="plan.error.value">{{plan.error.value}}</p>
          <div class="row-between wrap">
            <span>当前办理 · {{shortName(shopId)}} / {{today}}</span>
            <button v-for="store in others" class="btn-link" :key="store" :disabled="working" @click="change(store)">
              <ArrowLeftRight :size="14"/>切换到{{shortName(store)}}
            </button>
          </div>
        </template>
        <Refunds v-else-if="tab==='payments'" :items="row.items" :unit="row.currency"
          @open="id=>jump.move('/hq/returns',{id})"/>
        <AsyncState v-else :loading="plan.loading.value" :error="plan.error.value" @retry="plan.refresh">
          <div class="office-submenu">
            <div class="segments">
              <button v-for="k in routines" :key="k" :aria-pressed="selected===k" @click="selected=k">{{titles[k]}}</button>
            </div>
          </div>
          <PlanRows v-if="preview" :unit="row.currency" :step="preview"/>
        </AsyncState>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="row?.status==='draft'">
        <button v-for="(label,k) of decisions" :key="k" :class="k==='approved'?'btn-primary':'btn'"
          @click="reason='';sign=k">{{label}}</button>
      </template>
      <template v-else>
        <button v-for="r of available" :key="r.kind" class="btn-primary" :disabled="working||!plan.data.value"
          @click="choose(r.kind)">{{titles[r.kind]}}</button>
      </template>
    </template>
  </Modal>
  <OfficeNote v-if="sign" :title="decisions[sign]" :subtitle="code" :danger="sign!=='approved'"
     :confirm="decisions[sign]" :error="reason" :pending="working" prompt="签批意见" @close="sign=undefined" @save="submit"/>
  <Modal v-if="action&&preview&&row" size="lg" :title="titles[action]" :subtitle="code" submit="登记凭证"
     :error="reason" :pending="working" @close="action=undefined" @submit="book">
    <div class="stack">
      <PlanRows :step="preview" :unit="row.currency"/>
      <label class="field"><span>入账说明</span><input v-model.trim="memo" required></label>
      <label class="row-tight"><input type="checkbox" v-model="deferred">先入门店账，稍后补送地区</label>
    </div>
  </Modal>
</template>

<style scoped>
.posting { min-width: min(15rem,100%) }
</style>
