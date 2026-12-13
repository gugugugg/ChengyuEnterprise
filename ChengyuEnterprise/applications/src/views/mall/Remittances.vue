<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Plus } from 'lucide-vue-next'
import type { Accounts, Remittance, ReceiptPage } from '@/core/bursar'
import { useList, useRead } from '@/core/lists'
import { current, issue } from '@/core/district'
import { notify, useAction } from '@/core/notices'
import { amountStep, fromMinor, money, stamp, toMinor } from '@/core/format'
import { currency, today } from '@/core/station'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{accounts?:Accounts;tenant:string;version:number}>()
const emit=defineEmits<{book:[id:string];changed:[];instruction:[id:string]}>()
const reference=ref('')
const number=ref('')
const returned=ref(false)
const id=ref('')
const editing=ref(false)
const source=ref('')
const list=useList<Remittance>('mall/remittances',current(()=>({
  tenant:props.tenant,reference:reference.value,transaction_no:number.value,returned:returned.value?1:undefined,
})))
watch(()=>props.version,()=>list.refresh())
const {data:r,error,loading,refresh}=useRead<ReceiptPage>(()=>'mall/remittances/'+id.value,current(),()=>Boolean(id.value))
const available=computed(()=>r.value?r.value.amount-r.value.returns.reduce((n,item)=>n+item.amount,0):0)
const draft=reactive({
  transaction_no:'',reference:'',fund:'',posted:today.value,amount:'',fee:'0',destination:'',notes:'',early:false,
})
const {reason,working,perform}=useAction()
function begin(row?:ReceiptPage){
  source.value=row?.id||''
  draft.reference=row?.reference||reference.value
  draft.fund=row?.fund||props.accounts?.items[0]?.id||''
  draft.destination=row?.destination||''
  draft.transaction_no=draft.notes=''
  draft.posted=today.value
  draft.amount=row?fromMinor(available.value,currency.value):''
  draft.fee='0'
  draft.early=false
  editing.value=true
}
function register(){
  perform(async()=>{
    const route='mall/remittances'+(source.value?'/'+source.value+'/return':'')
    const key=await issue<Remittance>(route,{
      ...draft,reason:draft.notes,amount:toMinor(draft.amount,currency.value),fee:toMinor(draft.fee,currency.value),
    })
    notify(source.value?'退汇已入账':'柜面回单已入账',key.id)
    editing.value=false
    id.value=key.id
    emit('changed')
  },true)
}
</script>

<template>
  <div class="tools">
    <input v-model.trim="reference" aria-label="应付单号" placeholder="应付单号">
    <input v-model.trim="number" aria-label="银行流水号" placeholder="银行流水号">
    <label class="row-tight"><input type="checkbox" v-model="returned">仅退汇</label>
    <button class="btn" @click="begin()"><Plus :size="16"/>补登柜面回单</button>
  </div>
  <RecordSet :source="list" label="未查到柜款收付" hint="付款交接已登记的回单也列在此处。">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr><th>银行流水 / 记账日</th><th>付款行</th><th>商户 / 去向</th><th>应付单</th>
          <th>类型</th><th class="num">金额</th><th class="num">费用</th><th>凭证</th></tr></thead>
        <tbody><tr v-for="item in items" :key="item.id">
          <td><button class="btn-link" @click="id=item.id">{{item.transaction_no}}</button><p class="subtle">{{item.posted}}</p></td>
          <td>{{item.bank}}<p class="subtle">{{item.fund}}</p></td>
          <td>{{item.tenant}}<p class="subtle mono">{{item.destination}}</p></td>
          <td><button class="stub-number" @click="emit('book',item.reference)">{{item.reference}}</button></td>
          <td>{{item.reverse_of?'退汇':item.request?'批量':'柜面'}}</td>
          <td class="num">{{money(item.amount,currency)}}</td><td class="num">{{money(item.fee,currency)}}</td>
          <td>{{item.voucher}}</td>
        </tr></tbody>
      </table>
    </template>
  </RecordSet>
  <Modal v-if="id" title="商户收付凭据" :subtitle="id" size="lg" drawer @close="id=''">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="r" class="stack">
        <div class="row-between wrap">
          <h3>{{r.bank}}　{{r.transaction_no}}</h3>
          <span>{{r.operator}} · {{stamp(r.created)}}</span>
        </div>
        <dl class="paper-band">
          <div><dt>入账日</dt><dd>{{r.posted}}</dd></div>
          <div><dt>{{r.reverse_of?'退汇金额':'到账金额'}}</dt><dd>{{money(r.amount,currency,true)}}</dd></div>
          <div><dt>费用</dt><dd>{{money(r.fee,currency)}}</dd></div>
          <div v-if="!r.reverse_of"><dt>未退部分</dt><dd>{{money(available,currency)}}</dd></div>
        </dl>
        <dl class="detail-grid">
          <div><dt>付款专户</dt><dd>{{r.fund}}</dd></div>
          <div><dt>收款商户</dt><dd>{{r.tenant}}　{{r.destination}}</dd></div>
          <div><dt>关联应付</dt><dd><button class="stub-number" @click="emit('book',r.reference)">{{r.reference}}</button></dd></div>
          <div><dt>过账凭证</dt><dd>{{r.voucher}}</dd></div>
          <div v-if="r.request"><dt>付款申请</dt>
            <dd><button class="stub-number" @click="emit('instruction',r.request)">{{r.request}}</button></dd>
          </div>
          <div v-if="r.reverse_of"><dt>原收付凭据</dt>
            <dd><button class="stub-number" @click="id=r.reverse_of">{{r.reverse_of}}</button></dd>
          </div>
          <div class="span-all"><dt>摘要</dt><dd>{{r.notes||'—'}}</dd></div>
        </dl>
        <template v-if="r.offsets.length">
          <h3>核销分配</h3>
          <div class="surface grid-wrap"><table class="grid-table small">
            <thead><tr><th>受款单号</th><th>日期</th><th class="num">核销</th><th class="num">余款</th><th class="num">已退</th></tr></thead>
            <tbody><tr v-for="(a,i) in r.offsets" :key="i">
              <td class="mono">{{a.order}}</td><td>{{a.date}}</td><td class="num">{{money(a.applied,currency)}}</td>
              <td class="num">{{money(a.outstanding,currency)}}</td><td class="num">{{money(a.returned,currency)}}</td>
            </tr></tbody>
          </table></div>
        </template>
        <template v-if="r.returns.length">
          <h3>退汇明细</h3>
          <div v-for="t in r.returns" :key="t.id" class="row-between wrap">
            <button class="stub-number" @click="id=t.id">{{t.transaction_no}}</button>
            <span>{{t.posted}} · {{t.notes}}</span><strong>{{money(t.amount,currency,true)}}</strong>
          </div>
        </template>
      </div>
    </AsyncState>
    <template v-if="r&&!r.request&&!r.reverse_of&&available>0" #actions>
      <button class="btn" @click="begin(r)">柜面退汇</button>
    </template>
  </Modal>
  <Modal v-if="editing" :title="source?'柜面退汇':'补登柜面回单'" :subtitle="source||'独立收付　·　'+currency"
    submit="确认入账" :pending="working" :error="reason" @submit="register" @close="editing=false">
    <div class="form-grid">
      <template v-if="!source">
        <label class="field span-all"><span>付款专户</span>
          <select required v-model="draft.fund">
            <option value="">请选择</option>
            <option v-for="f in accounts?.items" :key="f.id" :value="f.id">{{f.bank}} / {{f.name}} · {{f.id}}</option>
          </select>
        </label>
        <label class="field"><span class="required">应付单号</span><input v-model.trim="draft.reference" required></label>
        <label class="field"><span>收款指示</span><input v-model.trim="draft.destination" placeholder="留空按应付单"></label>
      </template>
      <label class="field"><span class="required">银行流水号</span><input v-model.trim="draft.transaction_no" required></label>
      <label class="field"><span>记账日</span><input type="date" v-model="draft.posted" required></label>
      <label class="field"><span class="required">金额 · {{currency}}</span>
        <input type="number" v-model="draft.amount" :min="amountStep(currency)" :step="amountStep(currency)" required>
      </label>
      <label class="field"><span>手续费 · {{currency}}</span><input type="number" v-model="draft.fee" :step="amountStep(currency)"></label>
      <label v-if="!source" class="field-inline span-all"><input type="checkbox" v-model="draft.early">提前支付</label>
      <label class="field span-all"><span>{{source?'退汇原因':'备注'}}</span>
        <textarea v-model.trim="draft.notes" :required="!!source" rows="2"/>
      </label>
    </div>
  </Modal>
</template>
