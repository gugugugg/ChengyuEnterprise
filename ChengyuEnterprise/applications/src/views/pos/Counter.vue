<script setup lang="ts">
import { nextTick,onBeforeUnmount,onMounted,ref,shallowRef,watch } from 'vue'
import { ArrowRight,ChevronLeft,Clock3,FileClock,Keyboard,ReceiptText,ShoppingBasket } from 'lucide-vue-next'
import { type Page,get,post } from '@/core/rpc'
import { memberName,profile,type Member } from '@/core/club'
import { currency,operator,shift,refreshStatus,type StationSettings } from '@/core/station'
import { timeOf,money,numeric } from '@/core/format'
import { productAt,type Product,storeQuery } from '@/core/catalog'
import { type Receipt,type Sale,type Hold } from '@/core/trade'
import { scanBarcode,type Weight } from '@/core/equipment'
import { useRead } from '@/core/lists'
import { useAction,notify,showError } from '@/core/notices'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import ShiftOpen from './ShiftOpen.vue'
import ShiftPanel from './ShiftPanel.vue'
import WeighDialog from '../station/WeighDialog.vue'
import MemberEdit from '../club/MemberEdit.vue'
import ProductCard from '../catalog/ProductCard.vue'
import { useBasket,type Goods } from './basket'
import Cart from './Cart.vue'
import Shelf from './Shelf.vue'
import ItemEdit from './ItemEdit.vue'
import Adjustments from './Adjustments.vue'
import CustomerDesk from './CustomerDesk.vue'
import Benefits from './Benefits.vue'
import Savings from './Savings.vue'
import Waiting from './Waiting.vue'
import Checkout from './Checkout.vue'
import SaleComplete from './SaleComplete.vue'

const basket=useBasket()
const {items,quote,count,empty,member,current,selected,history,problem,calculating}=basket
const {read,consume,move}=useJump()
const {perform}=useAction()
const {data:settings}=useRead<StationSettings>('settings',storeQuery)
const pending=useRead<Page<Hold>>('holds',()=>({...storeQuery(),limit:1}))
const panel=ref('')
const nextAction=ref('')
const editing=ref<Goods>()
const chosen=shallowRef<Product>()
const receipt=shallowRef<Receipt>()
const scans=ref(0)
const shelf=ref<InstanceType<typeof Shelf>>()
const till=ref<InstanceType<typeof Cart>>()
const showCart=ref(false)
let queue=Promise.resolve()
const shortcuts=[
  ['F2','条码与商品搜索'],['F3','会员服务'],['F4','挂单'],['F5','取单'],
  ['F6','电子秤称重'],['F7','用券与积分'],['F8','开班或收款'],['F9','批量折让'],
  ['↑ / ↓','切换商品行'],['+ / −','增减选中行'],['Enter','编辑选中行'],['Delete','删除选中行'],
  ['Ctrl + Z','撤销上次操作'],['Esc','退出搜索或关闭弹窗'],
]
function focus() {
  if(window.matchMedia('(pointer:fine)').matches) shelf.value?.focus()
}
function close() {
  panel.value=''
  chosen.value=undefined
  editing.value=undefined
  nextAction.value=''
  nextTick(focus)
}
function start(name:string) {
  if(['pay','hold','recover'].includes(name)&&!shift.value) {
    nextAction.value=name
    panel.value='open'
  } else panel.value=name
}
function opened() {
  const follow=nextAction.value
  nextAction.value=''
  panel.value=follow
  if(!follow) focus()
}
function weigh(item?:Product) {
  chosen.value=item
  panel.value='weigh'
}
function edit(r:Goods) {
  editing.value=r
  selected.value=r.key
  panel.value='edit'
}
function add(product:Product) {
  if(product.weighted) return weigh(product)
  basket.add({product,quantity:1000,source:'touch'})
}
function capture(code:string,amount:number) {
  scans.value++
  queue=queue.then(async()=>{
    const scan=await scanBarcode(code,amount)
    const product=await productAt(scan.sku)
    if(product.weighted&&scan.source!=='scale') return weigh(product)
    basket.add({product,source:scan.source,quantity:scan.qty_milli,count:amount,label:scan.label_id})
  }).catch(showError).finally(()=>scans.value--)
}
function weighed(line:Weight) {
  perform(async()=>{
    const product=chosen.value||await productAt(line.sku)
    basket.add({product,source:'scale',quantity:line.qty_milli,label:line.id})
    close()
  })
}
function manual(product:Product,quantity:number) {
  basket.add({product,source:'manual',quantity})
  close()
}
function choose(person:Member) {
  basket.customer(person)
  close()
}
function pay() {
  if(empty.value) {
    if(!shift.value) start('open')
    else focus()
    return
  }
  if(problem.value) return notify(problem.value,'','error')
  if(scans.value||calculating.value||!quote.value) return
  start('pay')
}
function complete(sale:Receipt) {
  receipt.value=sale
  basket.reset()
  panel.value='complete'
  shelf.value?.refresh()
  refreshStatus().catch(showError)
}
function after() {
  showCart.value=false
  receipt.value=undefined
  close()
}
function last() {
  perform(async()=>{
    const latest=await get<Page<Sale>>('orders',{...storeQuery(),limit:1})
    if(!latest.total) return notify('本店暂无销售小票','','notice')
    await move('/pos/orders',{id:latest.items[0].id})
  })
}
function resumed() {
  pending.refresh()
  close()
}
async function hold(name:string) {
  const saved=await post<Hold>('holds',{...basket.payload.value,name})
  basket.reset()
  pending.refresh()
  showCart.value=false
  notify('已挂单',saved.name+' · '+saved.id)
}
function clear() {
  basket.reset()
  showCart.value=false
  return Promise.resolve()
}
function info(product:Product) {
  chosen.value=product
  panel.value='product'
}
function jump() {
  const sku=read('add')
  const memberId=read('member')
  const holds=read('holds')
  if(!sku&&!memberId&&!holds) return
  consume('add','member','holds')
  perform(async()=>{
    close()
    if(memberId) {
      const user=await profile(memberId)
      basket.customer(user)
      notify('已关联会员',memberName(user))
    }
    if(sku) add(await productAt(sku))
    if(holds) start('recover')
  })
}
watch(()=>[read('add'),read('member'),read('holds')],jump,{immediate:true})
watch(showCart,v=>{if(v) nextTick(()=>till.value?.showActive())})
function keys(e:KeyboardEvent) {
  if(e.isComposing||e.defaultPrevented||document.querySelector('dialog[open]')) return
  const element=e.target as HTMLElement
  const typing=element.matches('input,select,textarea')
  const row=current.value
  const key=e.key
  if(e.ctrlKey||e.metaKey) {
    if(key.toLowerCase()!=='z'||(typing&&(element as HTMLInputElement).value)) return
    if(history.value) basket.undo()
    e.preventDefault()
    return
  }
  switch(key) {
    case 'F2':showCart.value=false;nextTick(()=>shelf.value?.focus());break
    case 'F3':start('member');break
    case 'F4':if(!empty.value&&!scans.value) start('hold');break
    case 'F5':start('recover');break
    case 'F6':weigh();break
    case 'F7':if(!empty.value) start('benefits');break
    case 'F8':pay();break
    case 'F9':if(!empty.value) start('discount');break
    default:{
      if(!row||typing&&(element as HTMLInputElement).value) return
      if(key==='ArrowUp'||key==='ArrowDown') {
        const i=items.value.indexOf(row)+(key==='ArrowUp'?-1:1)
        if(items.value[i]) selected.value=items.value[i].key
      } else if(key==='+'||key==='-') {
        basket.change(row,row.qty_milli+(key==='+'?1:-1)*(row.product.weighted?100:1000))
      } else if(key==='Delete') basket.remove(row)
      else if(key==='Enter'&&!element.closest('button,a')) edit(row)
      else return
    }
  }
  e.preventDefault()
}
onMounted(()=>window.addEventListener('keydown',keys))
onBeforeUnmount(()=>window.removeEventListener('keydown',keys))
</script>

<template>
  <main class="counter" :class="{expanded:showCart}">
    <div class="counter-top">
      <button v-if="showCart" class="btn-link mobile" @click="showCart=false"><ChevronLeft :size="17"/>返回选品</button>
      <h1 v-else>收银台</h1>
      <span class="rule hide-mobile"/>
      <button v-if="shift" class="on-duty" title="查看当前班次" @click="start('shift')">
        <i/>{{ operator }} 当班　<span>{{ timeOf(shift.opened_at) }} 开班</span>
      </button>
      <button v-else class="on-duty closed" @click="start('open')"><Clock3 :size="15"/>待开班　<b>登记备用金</b></button>
      <div class="actions push">
        <button class="btn-text recent" @click="last"><ReceiptText :size="16"/>上笔小票</button>
        <RouterLink class="btn-text recent" to="/pos/shift"><FileClock :size="16"/>交接班<ArrowRight :size="14"/></RouterLink>
        <button class="btn-icon mobile" aria-label="查看快捷键" @click="start('help')"><Keyboard :size="19"/></button>
      </div>
    </div>
    <Shelf ref="shelf" :items="items" :scans="scans" @add="add" @scan="capture" @weigh="weigh" @open="info" @help="start('help')"/>
    <Cart ref="till" :basket="basket" :warn="!!settings?.low_stock" :tax="!!settings?.show_tax" :scans="scans"
      :holds="pending.data.value?.total||0" @pay="pay" @member="start('member')" @register="start('register')" @edit="edit"
      @hold="start('hold')" @recover="start('recover')" @clear="start('clear')" @discount="start('discount')"
      @benefits="start('benefits')" @offers="start('offers')"/>
    <div class="mobile-bar">
      <button class="btn-text" @click="start('recover')">取单 {{ pending.data.value?.total||'' }}</button>
      <button class="mobile-pay" @click="showCart=true">
        <ShoppingBasket :size="19"/><span>本单 {{ numeric(count) }} 件</span>
        <strong>{{ money(empty?0:quote?.net,currency,true) }}</strong><ArrowRight :size="17"/>
      </button>
    </div>
    <ShiftOpen v-if="panel==='open'" @close="close" @saved="opened"/>
    <ShiftPanel v-if="panel==='shift'&&shift" :id="shift.id" @close="close"/>
    <ProductCard v-if="panel==='product'&&chosen" :sku="chosen.sku" @close="close" @changed="shelf?.refresh()"/>
    <WeighDialog v-if="panel==='weigh'" :product="chosen" selling @add="weighed" @manual="manual" @close="close"/>
    <MemberEdit v-if="panel==='register'" @saved="choose" @close="close"/>
    <CustomerDesk v-if="panel==='member'" :member="member" @close="close" @choose="choose" @changed="basket.updateCustomer"/>
    <Benefits v-if="panel==='benefits'" :basket="basket" @close="close"/>
    <ItemEdit v-if="editing" :row="editing" @close="close" @save="(value,split)=>{basket.update(value,split);close()}" @remove="basket.remove(editing);close()"/>
    <Adjustments v-if="panel==='discount'" :basket="basket" @close="close"/>
    <Savings v-if="panel==='offers'&&quote" :quote="quote" @close="close"/>
    <Waiting v-if="panel==='recover'" :basket="basket" @close="close" @taken="resumed" @hold="start('hold')"/>
    <Checkout v-if="panel==='pay'&&quote" :payload="basket.payload.value" :quote="quote" :member="member" @close="close" @paid="complete"/>
    <SaleComplete v-if="receipt" :receipt="receipt" :settings="settings" @close="after"/>
    <Ask v-if="panel==='clear'" title="清空本单" submit="确认清空" danger :operation="clear" @close="close">
      <p>移除当前 {{ items.length }} 行商品及会员、抵扣信息？</p>
    </Ask>
    <Ask v-if="panel==='hold'" title="挂单" memo="挂单标记" :value="member?.name||'顾客 '+((pending.data.value?.total||0)+1)" submit="确认挂单" :operation="hold" @close="close">
      <p>本单 {{ items.length }} 行商品，取单时按实时价格重新计价。</p>
    </Ask>
    <Modal v-if="panel==='help'" title="收银快捷键" @close="close">
      <div class="keyboard-map">
        <div v-for="([key,label]) in shortcuts" :key="key" class="row-between"><span>{{ label }}</span><kbd>{{ key }}</kbd></div>
      </div>
    </Modal>
  </main>
</template>

<style scoped>
.counter {
  height:calc(100dvh - var(--bar-height)); min-height:575px; display:grid;
  padding:18px var(--space) 16px; gap:16px 20px;
  grid-template-rows:34px minmax(0,1fr);
  grid-template-columns:minmax(0,1fr) clamp(435px,34vw,610px);
}
.counter-top { grid-column:1/-1; display:flex; align-items:center; gap:17px; min-width:0 }
.counter-top h1 { font-size:22px }
.counter-top .actions { gap:21px; font-size:13px }
.on-duty { display:flex; gap:6px; align-items:center; color:var(--sea); font-size:13px }
.on-duty i { height:7px; width:7px; background:var(--positive); border-radius:50% }
.on-duty span { color:var(--quiet) }
.on-duty.closed { color:var(--copper) }
.closed b { font-weight:var(--medium) }
.on-duty:hover b,.on-duty:hover span { text-decoration:underline }
.mobile,.mobile-bar { display:none }
.keyboard-map { display:grid; grid-template-columns:1fr 1fr; gap:0 26px }
.keyboard-map>div { padding:13px 0; border-bottom:1px solid var(--rule) }
@media(max-width:1240px),(max-height:800px) {
  .counter { padding:13px var(--space); gap:11px 14px; grid-template-columns:minmax(0,1fr) 415px; grid-template-rows:30px minmax(0,1fr) }
}
@media(max-width:990px) {
  .counter { grid-template-columns:minmax(0,1fr) 379px; padding-inline:12px }
}
@media(max-width:840px) {
  .counter { grid-template-columns:minmax(0,1fr); grid-template-rows:30px minmax(0,1fr) 52px; gap:10px }
  .counter.expanded { grid-template-rows:30px minmax(0,1fr) }
  .mobile { display:inline-flex }
  .counter-top { gap:12px }
  .counter-top h1 { font-size:19px }
  .counter-top .actions { gap:0 }
  .counter-top .recent { display:none }
  .counter.expanded .shelf,.counter.expanded .mobile-bar,.counter:not(.expanded) .order { display:none }
  .mobile-bar { display:flex; align-items:center; gap:17px }
  .mobile-pay { display:flex; flex:1; align-items:center; gap:8px; padding:0 14px; background:var(--port); color:white; height:52px; border-radius:9px }
  .mobile-pay strong { margin-left:auto; color:white; font:600 21px var(--font-number) }
  .keyboard-map { grid-template-columns:1fr }
  .keyboard-map kbd { display:inline-block }
}
@media(max-width:450px) {
  .on-duty span { display:none }
  .counter { min-height:510px }
}
</style>
