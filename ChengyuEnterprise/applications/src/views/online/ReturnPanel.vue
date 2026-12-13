<script setup lang="ts">
import { computed,ref } from 'vue'
import { Printer,RefreshCw } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { command } from '@/core/commerce'
import { type RequestDetail,type Credit,type Result,stages,modes,reverseStages,progress } from '@/core/onlineCare'
import { doc,get,post } from '@/core/rpc'
import { money,qty,signedMoney,stamp } from '@/core/format'
import { conditions,printRefund } from '@/core/trade'
import { payments } from '@/core/labels'
import { storeName,shopId,shift } from '@/core/station'
import { notify,useAction } from '@/core/notices'
import { printSheets } from '@/core/paper'
import Ask from '@/shared/Ask.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import StepQty from '@/shared/StepQty.vue'
import ReturnRoute from './ReturnRoute.vue'
import ShiftOpen from '@/views/pos/ShiftOpen.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];order:[id:string]}>()
const path=doc('online/returns',props.id)
const {data:c,loading,error,refresh}=useRead<RequestDetail>(path)
const filter=()=>({store_id:c.value?.store_id})
const {data:result,loading:reading,error:dispute,refresh:recheck}=useRead<Result>(path+'/receipt',filter,()=>c.value?.state==='credited')
const {data:credit,loading:quoting,error:quoteError,refresh:reprice}=useRead<Credit>(path+'/credit',filter,()=>c.value?.state==='inspected')
const pending=computed(()=>!!c.value&&['new','working'].includes(c.value.state))
const authorised=computed(()=>c.value?.state==='approved')
const expired=computed(()=>!!c.value&&['declined','withdrawn'].includes(c.value.state))
const action=ref('')
const target=ref('')
const message=ref('')
const parcel=ref('')
const counts=ref<{position:number;name:string;kind:string;qty_milli:number;max:number;weighted:boolean;comment:string}[]>([])
const {perform,working,reason}=useAction()
const names:Record<string,string>={
  assign:'指派受理人',notes:'补充跟进记录',approve:'同意退货',decline:'拒绝申请',withdraw:'撤销申请',collect:'确认揽收',
  reopen:'重新受理',settle:'确认原路退款',
}
const memo:Record<string,string>={
  assign:'受理人姓名',notes:'联系情况',approve:'审核意见',decline:'拒绝原因',withdraw:'撤销原因',reopen:'重新受理原因',
}
function saved(data:RequestDetail) {
  c.value=data
  notify('线上售后已更新',stages[data.state]?.[0])
  emit('changed')
  action.value=''
}
async function send(note:string) {
  const current=c.value!
  saved(await post<RequestDetail>(path+'/'+action.value,{
    ...command(current.store_id),reason:note,owner:note,decision:note,message:note,parcel:parcel.value,
  }))
}
function collect(id:string) {
  parcel.value=id
  action.value='collect'
}
function label(id:string) {
  perform(async()=>{
    const slip=await get<{text:string}>(path+'/label',{...filter(),parcel:id})
    printSheets({title:'回程取件联',compact:true,receipt:slip.text})
  })
}
function prepare() {
  counts.value=c.value!.lines.map(r=>({
    position:r.position,name:r.name,kind:r.disposition,qty_milli:r.qty_milli,max:r.qty_milli,
    weighted:r.unit==='kg'||r.qty_milli%1000!==0,comment:'',
  }))
  target.value=''
  message.value=''
  reason.value=''
  action.value='intake'
}
function receive() {
  perform(async()=>{
    const lines=counts.value.map(({position,qty_milli,kind,comment})=>({position,qty_milli,kind,comment}))
    saved(await post<RequestDetail>(path+'/intake',{
      ...command(c.value!.store_id),receipt:target.value,message:message.value||undefined,lines,
    }))
  },true)
}
</script>

<template>
  <Modal size="lg" drawer title="线上售后单" :subtitle="id" @close="$emit('close')">
    <template #extra>
      <button class="btn-icon" aria-label="刷新售后" @click="refresh"><RefreshCw :size="17"/></button>
    </template>
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="c">
        <div class="row-between wrap">
          <div class="row-tight"><StateTag :value="c.state" :terms="stages"/><strong>{{ modes[c.mode] }}</strong></div>
          <DocRef :code="c.order_id" label="原订单号" link @open="$emit('order',c.order_id)"/>
        </div>
        <dl class="detail-grid">
          <div><dt>营业机构</dt><dd>{{ storeName(c.store_id) }}</dd></div>
          <div><dt>受理人</dt><dd>{{ c.owner||'未分派' }}</dd></div>
          <div><dt>申请时间</dt><dd>{{ stamp(c.issued) }}</dd></div>
          <div><dt>到期时间</dt><dd>{{ stamp(c.expires) }}</dd></div>
          <div><dt>电话</dt><dd>{{ c.phone }}</dd></div>
          <div><dt>取件地址</dt><dd>{{ c.address||'—' }}</dd></div>
        </dl>
        <p class="notch">{{ c.reason }}</p>
        <dl class="ribbon">
          <div><dt>申请 · {{ c.currency }}</dt><dd>{{ money(c.requested,c.currency) }}</dd></div>
          <div><dt>核准</dt><dd>{{ money(c.authorised,c.currency) }}</dd></div>
          <div><dt>已退</dt><dd class="price">{{ money(c.settled,c.currency) }}</dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr>
              <th>商品 / 货号</th><th class="num">申请</th><th class="num">实收</th>
              <th>处置</th><th class="num">金额</th><th class="num">已退</th>
            </tr></thead>
            <tbody><tr v-for="row in c.lines" :key="row.position">
              <td>{{ row.name }}<span class="aux">{{ row.sku }}</span></td>
              <td class="num">{{ qty(row.qty_milli) }}</td><td class="num">{{ qty(row.accepted_milli) }}</td>
              <td>{{ conditions[row.disposition] }}<span class="aux">{{ row.quality_note }}</span></td>
              <td class="num">{{ money(row.amount,c.currency) }}</td><td class="num">{{ money(row.paid,c.currency) }}</td>
            </tr></tbody>
          </table>
        </div>
        <div class="row-between" v-if="c.mode!=='counter'||c.collection.length">
          <h3>回程运单 · {{ c.collection.length }}</h3>
          <button v-if="authorised" class="btn-link" @click="action='parcel'">登记运单</button>
        </div>
        <div class="stack-tight" v-for="pack in c.collection" :key="pack.id">
          <div class="row-between wrap">
            <div class="row-tight"><StateTag :value="pack.state" :terms="reverseStages"/><DocRef :code="pack.tracking"/></div>
            <div class="actions">
              <button class="btn-link" :disabled="working" @click="label(pack.id)"><Printer :size="15"/>取件联</button>
              <button class="btn" v-if="authorised&&pack.state==='booked'" @click="collect(pack.id)">揽收</button>
            </div>
          </div>
          <span class="gloss">{{ pack.carrier }}　{{ pack.cartons }} 件　{{ money(pack.fee,c.currency,true) }}　{{ stamp(pack.appointment) }}</span>
          <span>{{ pack.customer }}　{{ pack.phone }}　{{ pack.pickup_address }}</span>
        </div>
        <AsyncState v-if="c.state==='inspected'" :loading="quoting" :error="quoteError" @retry="reprice">
          <template v-if="credit">
            <div class="row-between">
              <h3>实退试算</h3><strong>{{ money(credit.total,c.currency,true) }}</strong>
            </div>
            <div class="row-between" v-for="(method,i) in credit.methods" :key="i">
              <span>{{ payments[method.method] }}</span><strong>{{ money(method.amount,c.currency) }}</strong>
            </div>
            <p v-if="credit.variance" class="warning">与核准金额相差 {{ signedMoney(credit.variance,c.currency) }}</p>
            <button v-if="!shift&&c.store_id===shopId" class="btn-link" @click="action='shift'">开班办理退款</button>
          </template>
        </AsyncState>
        <AsyncState v-if="c.state==='credited'" :loading="reading" :error="dispute" @retry="recheck">
          <template v-if="result">
            <div class="row-between">
              <h3>退款联　<DocRef :code="c.counter_ref"/></h3>
              <button class="btn-link" @click="printRefund(result.note)">打印退款联</button>
            </div>
            <div class="notch row-between">
              <span>{{ result.reconciliation?'回款一致':'退款金额待核对' }}</span>
              <span>门店 {{ money(result.counter_total,c.currency) }}　区域 {{ money(result.central_total,c.currency) }}</span>
            </div>
          </template>
        </AsyncState>
        <div class="row-between">
          <h3>跟进记录</h3>
          <button class="btn-link" @click="action='notes'">补充记录</button>
        </div>
        <ol class="timeline">
          <li v-for="e in c.events" :key="e.seq">
            <strong>{{ progress[e.action]||e.action }}</strong>　{{ e.operator }}　<span class="gloss">{{ stamp(e.happened) }}</span>
            <p>{{ e.content }}</p>
          </li>
        </ol>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn-link negative" v-if="pending||authorised" @click="action='withdraw'">撤销申请</button>
      <button class="btn-link" v-if="pending" @click="action='decline'">拒绝申请</button>
      <span class="grow"/>
      <template v-if="pending">
        <button class="btn" @click="action='assign'">指派</button>
        <button class="btn-primary" @click="action='approve'">同意退货</button>
      </template>
      <button v-else-if="authorised||c?.state==='shipping'" class="btn-primary" @click="prepare">退回验收</button>
      <button v-else-if="expired" class="btn" @click="action='reopen'">重新受理</button>
      <button v-else-if="credit" class="btn-primary" @click="action='settle'">办理退款</button>
      <button v-else class="btn" @click="$emit('close')">关闭</button>
    </template>
  </Modal>
  <Ask v-if="c&&names[action]" :title="names[action]" :subtitle="c.id" :submit="names[action]" :operation="send"
    :memo="memo[action]" :danger="['decline','withdraw'].includes(action)" @close="action=''">
    <p v-if="action==='settle'">退回 {{ money(credit?.total,c.currency,true) }} 到原支付渠道，并生成门店退款单。</p>
    <p v-if="action==='approve'">本次批准退回 {{ c.lines.length }} 种商品，金额 {{ money(c.requested,c.currency,true) }}。</p>
    <p v-if="action==='collect'">回程单 {{ parcel }} 已交给揽件员。</p>
  </Ask>
  <ReturnRoute v-if="action==='parcel'&&c" :claim="c" @saved="saved" @close="action=''"/>
  <ShiftOpen v-if="action==='shift'" @close="action=''" @saved="action=''"/>
  <Modal v-if="action==='intake'" title="退回验收" :subtitle="id" size="lg"
    :pending="working" :error="reason" :disabled="!counts.some(x=>x.qty_milli>0)" submit="确认验收" @close="action=''" @submit="receive">
    <div class="stack">
      <div class="stack-tight" v-for="r in counts" :key="r.position">
        <div class="row-between"><strong>{{ r.name }}</strong><span>申请数量 {{ qty(r.max) }}</span></div>
        <div class="row-wide wrap">
          <StepQty v-model="r.qty_milli" :min="0" :max="r.max" :weighted="r.weighted" :label="r.name+'实收'"/>
          <select v-model="r.kind" :aria-label="r.name+'处置'">
            <option v-for="(value,key) in conditions" :key :value="key">{{ value }}</option>
          </select>
          <input class="grow" v-model.trim="r.comment" placeholder="外观或品质说明">
        </div>
      </div>
      <label class="field">回程收货凭据<input v-model.trim="target"></label>
      <label class="field">验收意见<textarea rows="2" v-model.trim="message"/></label>
    </div>
  </Modal>
</template>

<style scoped>
.ribbon { background:var(--light); border-radius:8px }
</style>
