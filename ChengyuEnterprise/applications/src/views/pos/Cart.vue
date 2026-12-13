<script setup lang="ts">
import { computed,nextTick,ref,watch } from 'vue'
import { BadgePercent,ChevronRight,Contact,Minus,Plus,ShoppingBasket,Ticket,Trash2,Undo2,UserRoundPlus,X } from 'lucide-vue-next'
import { type Basket,type Goods,baseAmount } from './basket'
import { currency,shift } from '@/core/station'
import { money,percent,qty,numeric } from '@/core/format'

const props=defineProps<{basket:Basket;holds:number;warn:boolean;tax:boolean;scans:number}>()
const emit=defineEmits<{
  member:[]
  discount:[]
  benefits:[]
  offers:[]
  edit:[row:Goods]
  clear:[]
  hold:[]
  recover:[]
  register:[]
  pay:[]
}>()
const {
  items,selected,current,history,member,quote,empty,count,problem,coupon,points,
  calculating,change,remove,customer,warnings,undo,calculate,
}=props.basket
const cost=(n?:number)=>money(n,currency.value)
const table=ref<HTMLDivElement>()
const message=computed(()=>warnings.value.map(r=>r.item.name+' 剩 '+qty(r.item.stock_milli)+r.item.unit).join('，'))
const activeOffers=computed(()=>quote.value?.offers||[])
const saving=computed(()=>quote.value?.discount||0)
const ready=computed(()=>Boolean(quote.value)&&!props.scans&&!calculating.value)
function adjust(r:Goods,by:number) {
  change(r,r.qty_milli+by*(r.product.weighted?100:1000))
}
function showActive() {
  const frame=table.value
  const row=frame?.querySelector<HTMLElement>('[data-current=true]')
  if(!frame||!row) return
  if(row.offsetTop<frame.scrollTop) frame.scrollTop=row.offsetTop
  if(row.offsetTop+row.offsetHeight>frame.scrollTop+frame.clientHeight)
    frame.scrollTop=row.offsetTop+row.offsetHeight-frame.clientHeight
}
watch([selected,count],()=>nextTick(showActive),{immediate:true})
defineExpose({showActive})
</script>

<template>
  <section class="order surface" aria-label="当前销售单">
    <div class="customer">
      <button v-if="member" class="card" @click="emit('member')">
        <span class="icon"><Contact :size="21"/></span>
        <span class="identity"><strong>{{ member.name }}</strong><span class="tag green">{{ member.tier }}</span>
          <small>{{ member.phone }}　·　{{ numeric(member.points) }} 积分</small></span>
        <ChevronRight :size="17"/>
      </button>
      <button v-else class="card" @click="emit('member')">
        <span class="icon"><UserRoundPlus :size="21"/></span><strong>添加会员</strong><kbd aria-hidden="true">F3</kbd>
        <span class="hint">手机号 / 会员卡</span>
      </button>
      <button v-if="member" class="btn-icon" aria-label="移除本单会员" @click="customer()"><X :size="17"/></button>
      <button v-else class="btn-link" @click="emit('register')">快速入会</button>
    </div>
    <div class="head">
      <h2>本单商品 <span>{{ numeric(count) }}</span></h2>
      <span class="grow"/>
      <button class="btn-text" :disabled="!history" aria-label="撤销上次操作" :title="history?'撤销'+history.title:'撤销上次操作'" @click="undo"><Undo2 :size="16"/>撤销</button>
      <span class="rule"/>
      <button class="btn-text" :disabled="empty" @click="emit('clear')"><Trash2 :size="15"/>清空</button>
    </div>
    <div class="labels" v-if="!empty"><span>名称 / 单价</span><span>数量</span><span class="right">金额</span><span/></div>
    <div class="lines" ref="table">
      <div v-if="empty" class="blank">
        <svg viewBox="0 0 140 109" width="130" aria-hidden="true">
          <ellipse cx="70" cy="95" rx="58" ry="8" fill="#edf2f1"/>
          <path d="M17 51L52 39L125 44L95 58Z" fill="#c2dad9"/>
          <path d="M17 51L95 58L125 44L120 79L92 94L25 86Z" fill="#8bb9b8"/>
          <path d="M17 51L95 58L92 94L25 86Z" fill="#cfe6e3"/>
          <path d="M13 46L95 53L128 39V48L95 63L13 55Z" fill="#8ab6b4"/>
          <path d="M13 46L46 34L128 39L95 53Z" fill="#d7eae6"/>
          <path d="M13 46L95 53V63L13 55Z" fill="#b0d4d0"/>
          <path d="M25 46L49 38L114 42L94 49Z" fill="#9bbeba"/>
          <path d="M44 37L70 10Q74 6 79 9L115 38M33 52L62 19Q65 16 69 18L92 55" fill="none" stroke="#629794" stroke-width="6" stroke-linecap="round"/>
          <path d="M34 64L36 79M47 65L48 80M60 67L61 82M73 68V83M85 69L84 84" stroke="#98c1bf" stroke-width="5" stroke-linecap="round"/>
        </svg>
        <strong>等待添加商品</strong>
        <p>扫描条码，或点选货架商品</p>
      </div>
      <article v-for="(r,i) in items" :key="r.key" :data-current="selected===r.key" @click="selected=r.key">
        <button class="goods" :aria-label="'编辑第'+(i+1)+'行'+r.product.name" @click="emit('edit',r)">
          <b>{{ r.product.name }}</b>
          <span>{{ cost(quote?.lines[i]?.price??r.product.price) }} / {{ r.product.unit }}
            <small v-if="r.discount_bp">折让 {{ percent(r.discount_bp) }}</small>
            <small v-else-if="r.label">秤签</small>
          </span>
        </button>
        <div class="number">
          <button :aria-label="'减少第'+(i+1)+'行'" @click.stop="adjust(r,-1)"><Minus :size="14"/></button>
          <button class="amount" :aria-label="'第'+(i+1)+'行数量'" @click="emit('edit',r)">{{ qty(r.qty_milli) }}</button>
          <button :aria-label="'增加第'+(i+1)+'行'" @click.stop="adjust(r,1)"><Plus :size="14"/></button>
        </div>
        <button class="line-value" @click="emit('edit',r)">
          <b>{{ cost(quote?.lines[i]?.net??baseAmount(r)) }}</b>
          <s v-if="quote?.lines[i]?.discount">{{ cost(quote.lines[i].gross) }}</s>
        </button>
        <button class="btn-icon small drop" :aria-label="'移除第'+(i+1)+'行商品'" @click.stop="remove(r)"><X :size="15"/></button>
      </article>
    </div>
    <div v-if="warn&&message" class="notice warning">{{ message }}</div>
    <div v-if="problem" role="alert" class="notice negative">
      <span>{{ problem }}</span>
      <button class="btn-link" v-if="coupon||points" @click="coupon='';points=0">清除用券与抵扣</button>
      <button v-else class="btn-link" @click="calculate">重新计价</button>
    </div>
    <div class="summary">
      <div class="shortcuts">
        <button class="btn" :disabled="empty" @click="emit('discount')"><BadgePercent :size="16"/>折让</button>
        <button class="btn" :class="{used:points||coupon}" :disabled="empty" @click="emit('benefits')"><Ticket :size="16"/>券与积分</button>
        <button class="btn" :disabled="empty||!!scans" @click="emit('hold')">挂单</button>
        <button class="btn" @click="emit('recover')">取单<span v-if="holds">{{ holds }}</span></button>
      </div>
      <div class="sums">
        <div class="row-between"><span>商品金额</span><span>{{ cost(quote?.gross??basket.gross.value) }}</span></div>
        <button class="row-between" :disabled="!quote" @click="emit('offers')">
          <span class="row-tight">优惠合计 <small v-if="activeOffers.length">{{ activeOffers.length }} 项优惠</small><ChevronRight v-if="quote" :size="14"/></span>
          <span :class="{warning:saving}">{{ saving?'−':'' }}{{ cost(saving) }}</span>
        </button>
      </div>
      <div class="total">
        <div class="stack-tight"><strong>应收 · {{ currency }}</strong>
          <small v-if="tax&&quote">含税 {{ cost(quote.tax) }}</small></div>
        <span aria-live="polite" :aria-busy="calculating">{{ empty?cost(0):cost(quote?.net) }}</span>
      </div>
      <button class="pay btn-primary" :disabled="!ready&&!!shift" @click="emit('pay')">
        <ShoppingBasket v-if="!empty" :size="21"/>
        <span>{{ shift?'收款':empty?'开班营业':'开班并收款' }}</span>
        <kbd aria-hidden="true">F8</kbd>
      </button>
    </div>
  </section>
</template>

<style scoped>
.order {
  display:flex; flex-direction:column; min-height:0; min-width:0; overflow:hidden;
  --inset:20px; --numbers:116px; --tail:96px;
}
.customer { display:flex; align-items:center; gap:4px; padding:11px var(--inset); min-height:74px; color:var(--port); background:#ebf5f3; border-bottom:1px solid #dcece9 }
.card { display:flex; flex:1; text-align:left; align-items:center; gap:10px; padding:3px 0; min-width:0 }
.card:focus-visible { outline-offset:0 }
.card strong { font-size:16px; color:var(--port) }
.card .hint { font-size:12px; color:#537875; margin-left:2px }
.icon { display:grid; place-items:center; width:38px; height:38px; border-radius:50%; background:#d6ede8 }
.identity { display:grid; grid-template-columns:auto auto; align-items:center; gap:3px 9px; justify-items:start }
.identity small { grid-column:1/3; color:#537875; font-size:12px }
.customer .btn-link { font-size:13px }
.head { display:flex; align-items:center; padding:16px var(--inset); gap:13px }
.head h2 { font-size:17px }
.head h2 span { color:var(--sea); margin-left:5px; font:600 19px var(--font-number) }
.head button { font-size:13px; color:var(--quiet) }
article,.labels { display:grid; grid-template-columns:minmax(0,1fr) var(--numbers) var(--tail) 25px; align-items:center; gap:8px; padding:13px var(--inset) }
.labels { font-size:12px; background:var(--light); color:var(--quiet); padding-block:7px }
.labels span:nth-child(2) { text-align:center }
.lines { position:relative; flex:1; overflow-y:auto; scrollbar-width:thin }
article { border-bottom:1px solid var(--rule); border-left:3px solid transparent; padding-left:calc(var(--inset) - 3px); cursor:pointer }
article:hover { background:var(--light) }
article[data-current=true] { border-left-color:var(--sea); background:var(--mist) }
.goods { display:grid; gap:4px; min-width:0; text-align:left }
.goods b { font-weight:var(--strong); color:var(--ink); font-size:15px }
.goods span,s { color:var(--quiet); font-size:13px }
.goods small { font-size:12px; color:var(--copper); margin-left:5px }
.number { display:grid; grid-template-columns:28px minmax(0,1fr) 28px; align-items:center; border-radius:6px; background:white; border:1px solid var(--line) }
.number button { min-height:33px; display:grid; place-items:center; color:var(--port) }
.amount { font:550 15px/1.25 var(--font-number); font-variant-numeric:tabular-nums }
.number button:hover { background:var(--foam) }
.line-value { text-align:right; display:grid; gap:2px }
.line-value b { font:600 18px/1.25 var(--font-number); color:var(--ink) }
.drop { color:var(--quiet) }
.blank { height:100%; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:5px; text-align:center; padding:24px 0 40px; color:var(--quiet) }
.blank strong { color:var(--text); font-size:16px; margin-top:10px }
.blank p { font-size:13px }
.notice { display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; padding:9px var(--inset); font-size:13px; background:var(--peach) }
.summary { display:grid; gap:13px; padding:15px var(--inset) var(--inset); border-top:1px solid var(--line); background:white }
.shortcuts { display:grid; grid-template-columns:1fr 1.25fr 1fr 1fr; gap:8px }
.shortcuts button { padding:0 5px }
.shortcuts button span { color:var(--sea); font:600 15px var(--font-number) }
.shortcuts button.used { background:var(--foam); border-color:#97c8bf; color:var(--port) }
.sums { display:grid; gap:6px; color:var(--text) }
.sums button { width:100% }
.sums button:hover:enabled { color:var(--sea) }
.sums small { color:var(--copper); font-size:12px }
.total { display:flex; align-items:center; justify-content:space-between; gap:12px; border-top:1px dashed var(--field); padding-top:13px }
.total>span { color:var(--port); font:600 clamp(32px,2.7vw,46px)/1.1 var(--font-number); letter-spacing:-.03em }
.total .stack-tight { gap:1px }
.total small { font-size:12px; color:var(--quiet) }
.pay { height:56px; width:100%; font-size:19px; letter-spacing:.05em; gap:12px }
.pay:disabled { opacity:1; color:#dfeceb; background:#6c8e94 }
@media(max-width:1240px) {
  .order { --inset:16px; --numbers:105px; --tail:76px }
  .hint { display:none }
  article,.labels { gap:5px }
  .number { grid-template-columns:26px minmax(0,1fr) 26px }
  .shortcuts { gap:6px }
}
@media(max-width:1000px),(max-height:780px) {
  .order { --inset:13px; --numbers:100px; --tail:71px }
  .customer { min-height:60px; padding-block:7px }
  .head { padding-block:12px }
  .summary { gap:10px; padding-top:12px }
  .total { padding-top:10px }
  .shortcuts .btn { font-size:13px }
  .shortcuts svg,.card kbd { display:none }
  .pay { height:48px }
  .line-value b { font-size:16px }
  .amount { font-size:14px }
  .blank svg { width:95px }
}
@media(max-width:470px) {
  .order { --inset:10px; --numbers:95px; --tail:65px }
  .shortcuts svg { display:none }
  .goods b { font-size:14px }
  .card .hint { display:none }
}
</style>
