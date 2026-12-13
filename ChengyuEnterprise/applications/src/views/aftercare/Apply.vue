<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { ArrowLeft, ArrowRight, ReceiptText, Search } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { type SaleProof, type Disposition, type Proposal, type Application, stages, dispositions } from '@/core/aftercare'
import { shop, storeShort, shopId } from '@/core/station'
import { money, milli, qty, quantityInput, stamp } from '@/core/format'
import { payments } from '@/core/labels'
import { notify, useAction } from '@/core/notices'
import { useRead } from '@/core/lists'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{ticket?:string}>()
const emit=defineEmits<{close:[];open:[code:string];created:[item:Application]}>()
const entry=ref(props.ticket||'')
const key=ref(entry.value)
const reasonText=ref('')
const name=ref('')
const telephone=ref('')
const service=ref('')
const placement=ref<Disposition>('inspect')
const entries=ref<{position:number;quantity:string|number;kind:Disposition}[]>([])
const {data:info,error,loading,refresh}=useRead<SaleProof>(
  ()=>key.value?'agency/origins/'+encodeURIComponent(key.value):'',current(),
)
const work=computed(()=>info.value?.cases.filter(s=>s.store_id===shopId.value&&['assigned','open','waiting'].includes(s.status))||[])
const quote=shallowRef<Proposal>()
const {working,reason,perform}=useAction()
const choices=computed(()=>info.value?.receipt.lines.flatMap((r,i)=>{
  const row=entries.value[i]
  return row&&milli(row.quantity)>0?[{
    position:r.position,sku:r.sku,qty_milli:milli(row.quantity),kind:row.kind,
  }]:[]
})||[])
const header=computed(()=>({
  reason:reasonText.value,ticket:key.value,lines:choices.value,customer:name.value,
  disposition:placement.value,contact:telephone.value,local_case:service.value||undefined,
}))
const copies=computed(()=>info.value?.pending||[])
const preview=computed(()=>quote.value?.proposed)
const warning=computed(()=>{
  const home=info.value
  if (!home) return ''
  if (!home.same_currency) return '营业币种不同，请到原币种门店办理。'
  if (home.preliminary) return '地区还未收到原票，请联系销售店递送。'
  if (!home.in_service) return '没有可受理的主办席位，请向原销售店申请。'
  if (!home.receipt.lines.some(r=>r.available_milli>0)) return '本单已全部退货或被其他委托占用。'
  return ''
})
const enabled=computed(()=>!warning.value&&!!info.value&&(!!choices.value.length||!!service.value))
const canSubmit=computed(()=>quote.value?quote.value.ready:enabled.value)
watch(info,sale=>{
  name.value=sale?.customer?.name||''
  service.value=telephone.value=reasonText.value=''
  entries.value=sale?.receipt.lines.map(r=>({position:r.position,quantity:'',kind:placement.value}))||[]
})
watch(service,key=>{
  const request=work.value.find(s=>s.id===key)
  if (request) reasonText.value=request.reason
})
watch(placement,value=>entries.value.forEach(r=>r.kind=value))
function lookup() {
  reason.value=''
  const text=entry.value.trim().toUpperCase()
  if (key.value===text) refresh()
  else key.value=text
}
function next() {
  perform(async()=>{
    if (!quote.value) {
      quote.value=await issue<Proposal>('agency/requests/quote',header.value)
    } else {
      const item=await issue<Application>('agency/requests',header.value)
      notify('已送交联合柜面',item.id)
      emit('created',item)
    }
  },true)
}
function all() {
  info.value?.receipt.lines.forEach((line,i)=>{
    entries.value[i].quantity=line.available_milli?quantityInput(line.available_milli):''
  })
}
</script>

<template>
  <Modal title="按原票受理" :subtitle="shop.name+' · '+(preview?'退款试算':'售后申请')" size="xl"
      :submit="quote?'提交地区受理':'试算退款'" :disabled="!canSubmit" :pending="working" :error="reason" @close="emit('close')" @submit="next">
    <div class="stack">
      <div class="tools ticket-entry" v-if="!quote">
        <input autofocus aria-label="原销售小票" placeholder="扫描或输入原销售小票号" v-model.trim="entry"
          @keydown.enter.prevent="lookup">
        <button type="button" class="btn" :disabled="!entry||loading" @click="lookup">
          <Search :size="16"/>查原票
        </button>
      </div>
      <AsyncState :error="error" :loading="loading" :empty="!key" @retry="refresh">
        <template #empty>
          <ReceiptText :size="28"/>
          <p>请出示原销售小票。</p>
          <small>接受同币种营业店已委托的销售票。实付时使用当前门店班次。</small>
        </template>
        <template v-if="info">
          <div class="row-between wrap">
            <strong class="row-tight">{{shortName(info.sale)}} <ArrowRight :size="16"/> {{storeShort(shop)}}</strong>
            <span class="mono">{{info.receipt.business_date}} · {{info.ticket}}</span>
          </div>
          <p v-if="warning" class="attention-line warn">{{warning}}</p>
          <p v-else class="attention-line">
            {{info.center}} / {{info.assigned}}　{{info.same_warehouse?'同仓留存':'由受理店仓库接收'}}
          </p>
          <dl class="paper-band surface">
            <div><dt>原票实收</dt><dd>{{money(info.amount,info.currency,true)}}</dd></div>
            <div><dt>累计退款</dt><dd>{{money(info.receipt.refunded,info.currency)}}</dd></div>
            <div><dt>在办占用</dt><dd>{{money(info.receipt.held||0,info.currency)}}</dd></div>
            <div><dt>{{preview?'本次拟退':'当前可退'}}</dt>
              <dd class="success">{{money(preview?preview.amount:info.receipt.remaining,info.currency,true)}}</dd>
            </div>
          </dl>
          <template v-if="quote&&preview">
            <div class="row-between wrap">
              <strong>{{name||'散客'}} · {{reasonText}}</strong>
              <span>{{service||'随单建售后工单'}}</span>
            </div>
            <div class="grid-wrap">
              <table class="grid-table">
                <thead><tr>
                  <th>行</th><th>实物</th><th>去向</th><th class="num">退货量</th><th class="num">内含税</th><th class="num">应退</th>
                </tr></thead>
                <tbody>
                  <tr v-for="r in preview.lines" :key="r.position">
                    <td>{{r.original_position}}</td><td>{{r.name}}<span class="aux">{{r.sku}}</span></td>
                    <td><StateTag :terms="dispositions" :value="r.kind"/></td><td class="num">{{qty(r.qty_milli)}} {{r.unit}}</td>
                    <td class="num">{{money(r.tax,info.currency)}}</td><td class="num">{{money(r.amount,info.currency)}}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-if="quote.short.length" class="attention-line warn">
              <p v-for="r in quote.short" :key="r.line">第 {{r.line}} 行还差 {{qty(r.missing)}}，请确认其他窗口受理情况。</p>
            </div>
            <section class="surface">
              <div class="body-line" v-for="(p,i) in preview.payments" :key="i">
                <span>{{payments[p.method]||p.method}}　{{p.reference}}</span><strong>{{money(p.amount,info.currency,true)}}</strong>
              </div>
              <div class="body-line">
                <span>地区拟核 {{money(quote.regional_amount,info.currency,true)}}</span>
                <span>本次退货后余额 {{money(preview.remaining,info.currency,true)}}</span>
              </div>
            </section>
          </template>
          <template v-else>
            <div class="surface" v-if="copies.length||info.refunds.length">
              <div class="body-line" v-for="r in copies" :key="r.id">
                <button type="button" class="stub-number" @click="emit('open',r.id)">{{r.id}}</button>
                <span>{{shortName(r.store_id)}}　{{money(r.amount,info.currency,true)}}</span>
                <StateTag :value="r.status" :terms="stages"/>
              </div>
              <div class="body-line" v-for="r in info.refunds" :key="r.id">
                <span class="mono">{{r.id}}</span><span>{{stamp(r.created_at)}} · {{shortName(r.store_id)}}</span>
                <span>已退 {{money(r.amount,info.currency,true)}}</span>
              </div>
            </div>
            <div class="row-between wrap">
              <strong>销售明细</strong>
              <button v-if="!service" type="button" class="btn-link" @click="all">填入全部可退数量</button>
              <label class="row-tight" v-if="work.length">引用本店工单
                <select v-model="service">
                  <option value="">新办</option>
                  <option v-for="r of work" :key="r.id" :value="r.id">{{r.id}} · {{r.reason}}</option>
                </select>
              </label>
            </div>
            <div class="grid-wrap">
              <table class="grid-table">
                <thead><tr>
                  <th>商品</th><th class="num">售出</th><th class="num">已退</th><th class="num">可退</th>
                  <th class="num">可退金额</th><th v-if="!service">去向</th><th v-if="!service" class="num">本次退货</th>
                </tr></thead>
                <tbody>
                  <tr v-for="(r,i) of info.receipt.lines" :key="r.position">
                    <td class="nowrap">{{r.name}}<span class="aux">{{r.sku}} / {{r.unit}}</span></td>
                    <td class="num">{{qty(r.qty_milli)}}</td><td class="num">{{qty(r.returned_milli)}}</td>
                    <td class="num">{{qty(r.available_milli)}}</td><td class="num">{{money(r.available,info.currency)}}</td>
                    <template v-if="!service&&entries[i]">
                      <td><select v-model="entries[i].kind" :aria-label="r.name+'去向'" :disabled="!r.available_milli">
                        <option v-for="([title],key) of dispositions" :key="key" :value="key">{{title}}</option>
                      </select></td>
                      <td class="num">
                        <input class="number-input" type="number" v-model="entries[i].quantity" placeholder="0"
                          min="0" step="0.001" :max="r.available_milli/1000" :disabled="r.available_milli<=0" :aria-label="r.name+'退货数量'">
                      </td>
                    </template>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="form-grid" v-if="!warning">
              <label class="field"><span>顾客</span><input v-model.trim="name" :placeholder="info.customer?.id||'散客'"></label>
              <label class="field"><span>联系电话</span><input type="tel" v-model.trim="telephone"></label>
              <label class="field"><span>退货原因</span><input required v-model.trim="reasonText" placeholder="记录顾客说明"></label>
              <label class="field"><span>整单去向</span>
                <select v-model="placement">
                  <option v-for="([title],k) of dispositions" :key="k" :value="k">{{title}}</option>
                </select>
              </label>
            </div>
          </template>
        </template>
      </AsyncState>
    </div>
    <template #leading>
      <button type="button" class="btn" v-if="quote" @click="quote=undefined;reason=''"><ArrowLeft :size="15"/>返回填写</button>
    </template>
  </Modal>
</template>

<style scoped>
.ticket-entry { padding: 0; border: 0 }
.ticket-entry input { flex: 1; min-width: 165px }
</style>
