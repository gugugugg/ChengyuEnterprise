<script setup lang="ts">
import { computed,onBeforeUnmount,onMounted,ref,shallowRef } from 'vue'
import { Banknote,Check,CreditCard,Delete,Gift,Layers2,Nfc,Smartphone,WalletCards } from 'lucide-vue-next'
import { post } from '@/core/rpc'
import { payments } from '@/core/labels'
import { useAction } from '@/core/notices'
import { money,qty,toMinor,fromMinor,places,numeric } from '@/core/format'
import { type Part,prepare,paymentLine } from '@/core/tenders'
import { type Payment,paymentAction } from '@/core/equipment'
import { type Receipt,type Quote } from '@/core/trade'
import { type Customer,type SaleInput } from './basket'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import TenderRows from '@/shared/TenderRows.vue'
import Collect from '../station/Collect.vue'

const props=defineProps<{quote:Quote;payload:SaleInput;member?:Customer}>()
const emit=defineEmits<{close:[];paid:[receipt:Receipt]}>()
const {perform,working,reason}=useAction()
const {net:due,currency:unit}=props.quote
const moneyText=(x:number)=>money(x,unit,true)
const stored=computed(()=>props.member?.currency===unit?props.member.balance:0)
const channels=computed(()=>[
  {id:'cash',icon:Banknote},{id:'wallet',icon:Smartphone},{id:'card',icon:CreditCard},
  {id:'gift',icon:Gift},...(stored.value?[{id:'balance',icon:WalletCards}]:[]),{id:'mixed',icon:Layers2},
])
const mode=ref('cash')
const cash=ref(fromMinor(due,unit))
const parts=ref<Part[]>([])
const against=ref('')
const active=ref<number>()
const completed=shallowRef<Payment>()
const cancelling=ref(false)
const leave=ref(false)
const touch=ref(false)
const cashField=ref<HTMLInputElement>()
const settle=ref<HTMLElement>()
const precision=places(unit)
const preset=computed(()=>{
  const steps=unit==='JPY'?[500,1000,5000,10000]:[1000,2000,5000,10000]
  const next=Math.ceil(due/steps.at(-1)!)*steps.at(-1)!
  return [...new Set([...steps,next])].filter(s=>s>due)
})
const method=computed(()=>mode.value==='mixed'?parts.value:[
  {method:mode.value,amount:mode.value==='cash'?cash.value:fromMinor(due,unit),reference:against.value},
])
const tender=computed(()=>prepare(method.value,unit,due))
const blocked=computed(()=>{
  const t=tender.value
  if(t.balance>stored.value) return '储值余额不足，可使用组合支付补足'
  if(t.change>t.cash) return '非现金支付不能找零'
  if(t.missing) return '还需收取 '+moneyText(t.missing)
  if(completed.value&&!t.payments.some(x=>x.reference===completed.value!.authorisation&&x.method===completed.value!.method&&x.amount===completed.value!.amount))
    return '终端已收款，请保留该笔授权和金额，或先撤销终端收款'
  return ''
})
const assisted=computed(()=>method.value.map((line,index)=>({
  index,method:line.method,amount:toMinor(line.amount,unit),reference:line.reference,
})).filter(p=>['wallet','card'].includes(p.method)&&!p.reference&&p.amount>0))
function choose(id:string) {
  if(mode.value===id) return
  if(id==='mixed') {
    const first=mode.value
    const value=first==='balance'?Math.min(due,stored.value):first==='cash'?Math.min(due,toMinor(cash.value,unit)):due
    parts.value=[{...paymentLine(first,value,unit),reference:against.value},paymentLine(first==='cash'?'wallet':'cash',due-value,unit)]
  }
  against.value=''
  reason.value=''
  mode.value=id
}
function useCash(n:number) {
  cash.value=fromMinor(n,unit)
  touch.value=false
}
function type(key:string) {
  let value=touch.value?String(cashField.value?.value||''):''
  if(key==='delete') value=value.slice(0,-1)
  else if(key==='.') {
    if(value.includes('.')) return
    value=(value||'0')+'.'
  } else {
    if(value.includes('.')&&value.split('.')[1].length>=precision) return
    value=(value==='0'?'':value)+key
  }
  cash.value=value
  touch.value=true
}
function collected(pay:Payment) {
  const i=active.value!
  completed.value=pay
  if(mode.value==='mixed') parts.value[i].reference=pay.authorisation!
  else against.value=pay.authorisation!
  active.value=undefined
}
async function revoke() {
  const approved=completed.value!
  await paymentAction(approved.id,'cancel')
  if(mode.value==='mixed') {
    const row=parts.value.find(p=>p.reference===approved.authorisation)
    if(row) row.reference=''
  } else against.value=''
  completed.value=undefined
}
function close() {
  if(completed.value) leave.value=true
  else emit('close')
}
async function park() {
  emit('close')
}
function submit() {
  if(blocked.value) return
  perform(async()=>{
    const receipt=await post<Receipt>('orders',{...props.payload,payments:tender.value.payments})
    emit('paid',receipt)
  },true)
}
function keys(e:KeyboardEvent) {
  if(e.key==='F8'&&active.value==null&&!cancelling.value&&!leave.value) {
    e.preventDefault()
    settle.value?.closest('form')?.requestSubmit()
  }
}
onMounted(()=>window.addEventListener('keydown',keys))
onBeforeUnmount(()=>window.removeEventListener('keydown',keys))
</script>

<template>
  <Modal title="收款" :subtitle="member?member.name+' · '+member.tier:'散客'" size="lg" :error="reason"
    :submit="due?'确认收款':'确认免单'" :disabled="!!blocked" :pending="working" @submit="submit" @close="close">
    <div ref="settle" class="settle">
      <aside>
        <div class="pay-hero">
          <span>应收 · {{ unit }}</span>
          <strong>{{ moneyText(due) }}</strong>
          <p>共 {{ quote.lines.length }} 行，已优惠 {{ moneyText(quote.discount) }}</p>
        </div>
        <div class="slip">
          <div v-for="r in quote.lines" :key="r.position">
            <span>{{ r.name }}<small>× {{ qty(r.qty_milli) }} {{ r.unit }}</small></span>
            <span>{{ money(r.net,unit) }}</span>
          </div>
        </div>
        <div class="member" v-if="member">
          <span>抵扣 {{ numeric(quote.points_used) }} 积分</span><span>预计赠送 {{ numeric(quote.earned) }} 分</span>
        </div>
      </aside>
      <main class="stack" v-if="due">
        <div class="method">
          <button type="button" v-for="r in channels" :key="r.id" :aria-pressed="mode===r.id" :disabled="!!completed&&mode!==r.id" @click="choose(r.id)">
            <component :is="r.icon" :size="17"/>{{ payments[r.id] }}
          </button>
        </div>
        <template v-if="mode==='cash'">
          <label class="cash">现金实收
            <input ref="cashField" type="text" inputmode="decimal" :pattern="precision?'[0-9]+([.][0-9]{0,2})?':'[0-9]+'"
              :title="precision?'请输入金额，保留两位小数':'请输入整数日元'" aria-label="现金实收"
              v-model="cash" required autofocus @focus="cashField?.select()" @input="touch=true">
          </label>
          <div class="preset">
            <button type="button" class="btn btn-small" @click="useCash(due)">收整</button>
            <button type="button" v-for="n in preset" :key="n" class="btn btn-small" @click="useCash(n)">{{ n/(10**precision) }}</button>
          </div>
          <div class="keys">
            <button type="button" v-for="n in ['7','8','9','4','5','6','1','2','3',precision?'.':'00','0']" :key="n" @click="type(n)">{{ n }}</button>
            <button type="button" aria-label="退格" @click="type('delete')"><Delete :size="20"/></button>
          </div>
          <div class="change" v-if="!tender.missing">找零<strong>{{ moneyText(tender.change) }}</strong></div>
        </template>
        <template v-else-if="mode==='mixed'">
          <TenderRows v-model="parts" :unit="unit" :due="due" :allow-balance="!!stored" allow-change :balance="stored"/>
        </template>
        <div v-else-if="mode==='balance'" class="stack">
          <div class="row-between"><span>会员储值</span><strong>{{ moneyText(stored) }}</strong></div>
          <div class="row-between"><span>本次消费</span><strong>{{ moneyText(due) }}</strong></div>
          <div class="change" v-if="stored>=due">消费后余额<strong>{{ moneyText(stored-due) }}</strong></div>
          <button class="btn" type="button" v-else @click="choose('mixed')">使用全部余额，现金补足</button>
        </div>
        <template v-else>
          <div class="row-between"><span>{{ payments[mode] }}</span><strong class="price-big">{{ moneyText(due) }}</strong></div>
          <label class="field">{{ mode==='gift'?'购物卡号':'渠道流水或终端授权号' }}
            <input type="text" :readonly="!!completed" v-model.trim="against" :placeholder="mode==='gift'?'输入或扫描卡号':'已独立收款可录入流水号'">
          </label>
        </template>
        <div class="authorised" v-if="completed">
          <div class="row-between"><span class="row-tight success"><Check :size="16"/>终端已收 {{ moneyText(completed.amount) }}</span>
            <button type="button" class="btn-link danger" @click="cancelling=true">撤销终端收款</button></div>
          <small>授权号 {{ completed.authorisation }}</small>
        </div>
        <template v-else>
          <button class="btn-outline btn-large" type="button" v-for="r in assisted" :key="r.index" @click="active=r.index">
            <Nfc :size="17"/>终端收取{{ payments[r.method] }} {{ moneyText(r.amount) }}
          </button>
        </template>
        <p v-if="blocked" class="warning" role="status">{{ blocked }}</p>
      </main>
      <div v-else class="stack"><h2>本单无需另收款</h2><p>确认后登记本次交易。</p></div>
    </div>
    <template #leading><span class="subtle">实收　<strong>{{ moneyText(tender.collected) }}</strong></span></template>
    <Collect v-if="active!=null" :amount="toMinor(method[active].amount,unit)" :method="method[active].method" @close="active=undefined" @collected="collected"/>
    <Ask v-if="cancelling&&completed" title="撤销终端收款" submit="确认撤销" :operation="revoke" danger @close="cancelling=false">
      <p>{{ payments[completed.method] }} {{ moneyText(completed.amount) }}，授权号 {{ completed.authorisation }}。</p>
    </Ask>
    <Ask v-if="leave&&completed" title="保留终端回执并退出" submit="保留回执" :operation="park" @close="leave=false">
      <p>终端已收 {{ moneyText(completed.amount) }}。请保留授权号 {{ completed.authorisation }}，再次收款时录入该号码关联交易。</p>
    </Ask>
  </Modal>
</template>

<style scoped>
.settle { display:grid; grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr); gap:24px }
.settle aside { min-width:0 }
.pay-hero { background:var(--dock); padding:21px; color:#d1e6e4; border-radius:9px }
.pay-hero strong { display:block; font:600 clamp(28px,3vw,37px)/1.2 var(--font-number); color:white; margin:8px 0; overflow-wrap:anywhere }
.pay-hero p,.member { font-size:12px }
.slip { overflow-y:auto; max-height:285px; padding:2px }
.slip>div { display:flex; justify-content:space-between; padding:11px 0; gap:6px; border-bottom:1px solid var(--rule) }
.slip small { display:block; font-size:12px; color:var(--quiet) }
.member,.change { display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; color:var(--sea); margin-top:8px }
.method { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:7px }
.method button,.keys button { display:flex; align-items:center; justify-content:center; border:1px solid var(--field); height:43px; gap:5px; font-weight:var(--medium) }
.method button[aria-pressed=true] { border-color:var(--sea); background:var(--foam); color:var(--port) }
.cash { display:grid; gap:6px }
.cash input { font:600 26px var(--font-number); height:52px; text-align:right }
.preset { display:grid; grid-auto-flow:column; gap:7px }
.preset button { padding-inline:6px; color:var(--port) }
.keys { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px }
.keys button { font:500 21px var(--font-number); background:var(--light); border-color:var(--rule) }
.keys button:hover { background:var(--foam) }
.keys button:active { background:var(--glass) }
.change { margin-top:0 }
.change strong { font:600 25px var(--font-number); color:var(--sea) }
.authorised { background:var(--mist); padding:13px; border-radius:var(--radius) }
@media(max-width:720px) {
  .settle { grid-template-columns:1fr; gap:14px }
  .slip { display:none }
  .pay-hero { padding:14px 17px }
  .pay-hero strong { margin:4px 0 }
  .method button { font-size:13px }
  .keys button { height:38px }
  .settle main { gap:10px }
}
</style>
