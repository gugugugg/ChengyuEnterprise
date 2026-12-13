<script setup lang="ts">
import { computed,nextTick,onMounted,ref,watch } from 'vue'
import { Barcode,Boxes,Check,ChevronDown,ChevronLeft,ChevronRight,Grid2x2,Keyboard,List,Package,Scale,Search,ScanBarcode,X } from 'lucide-vue-next'
import { useList,useRead } from '@/core/lists'
import { type ItemGroup,type Product,storeQuery } from '@/core/catalog'
import { currency } from '@/core/station'
import { money,qty,numeric } from '@/core/format'
import { packageArt,departmentInk } from './packaging'
import type { Goods } from './basket'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import RetailArt from './RetailArt.vue'

const props=defineProps<{items:Goods[];scans:number}>()
const emit=defineEmits<{
  add:[product:Product]
  scan:[code:string,count:number]
  weigh:[]
  help:[]
  open:[product:Product]
}>()
const {data:departments}=useRead<string[]>('categories',storeQuery)
const {data:groups}=useRead<ItemGroup[]>('assortments',storeQuery)
const search=ref<HTMLInputElement>()
const input=ref('')
const code=ref('')
const category=ref('')
const group=ref('')
const multiple=ref(1)
const grid=ref(localStorage.getItem('cy.pos-layout')!=='list')
const section=ref<HTMLElement>()
const frame=ref<HTMLElement>()
const pick=ref(false)
const count=computed(()=>props.items.reduce((m,r)=>m.set(r.sku,(m.get(r.sku)||0)+r.qty_milli),new Map<string,number>()))
const feed=useList<Product>('products',()=>({
  ...storeQuery(),category:code.value?'':category.value,group:code.value?'':group.value,
  active:1,q:code.value,
}),{size:20})
const {page,pages,total,loading,error,items,refresh}=feed
const cards=computed(()=>items.value.map(item=>({
  item,picture:packageArt(item),ink:departmentInk[item.category],amount:count.value.get(item.sku),
})))
const active=computed(()=>group.value||category.value)
const first=computed(()=>Math.max(0,(departments.value||[]).indexOf(category.value)))
const sections=computed(()=>(departments.value||[]).slice(0,Math.max(6,first.value+1)))
const tip=computed(()=>code.value?'没有找到“'+code.value+'”':'当前分类暂无在售商品')
let timer:number
watch(grid,value=>localStorage.setItem('cy.pos-layout',value?'grid':'list'))
watch(items,()=>frame.value?.scrollTo({top:0}))
function find() {
  window.clearTimeout(timer)
  timer=window.setTimeout(()=>code.value=input.value.trim(),230)
}
function focus() {
  search.value?.focus({preventScroll:true})
  search.value?.select()
}
function clear() {
  window.clearTimeout(timer)
  code.value=input.value=''
  multiple.value=1
  focus()
}
function submit() {
  const text=input.value.trim()
  if(!text) return focus()
  const amount=Number(multiple.value)||1
  if(/^[0-9a-z_-]+$/i.test(text)&&/\d/.test(text)) {
    emit('scan',text,amount)
    clear()
    return
  }
  if(code.value===text&&items.value.length===1&&total.value===1) {
    choose(items.value[0])
    return
  }
  window.clearTimeout(timer)
  code.value=text
}
function choose(item:Product) {
  if(multiple.value>1&&!item.weighted) emit('scan',item.sku,multiple.value)
  else emit('add',item)
  if(input.value) clear()
  else {
    multiple.value=1
    if(window.matchMedia('(pointer:fine)').matches) focus()
  }
}
async function use(name='',kind='category') {
  category.value=kind==='category'?name:''
  group.value=kind==='group'?name:''
  pick.value=false
  clear()
  await nextTick()
  const node=section.value?.querySelector<HTMLButtonElement>('[aria-pressed=true]')
  if(node&&section.value) section.value.scrollLeft=node.offsetLeft-10
}
onMounted(()=>{
  if(window.matchMedia('(pointer:fine)').matches) focus()
})
defineExpose({focus,refresh,clear})
</script>

<template>
  <section class="shelf" aria-label="选择商品">
    <RetailArt/>
    <header>
      <div class="entry">
        <ScanBarcode :size="22"/>
        <input ref="search" aria-label="扫码或搜索商品" type="text" enterkeyhint="search" autocomplete="off" v-model="input"
          placeholder="扫条码，或输入货号、品名" @input="find" @keydown.enter="e=>{if(!e.isComposing&&input.trim()){e.preventDefault();submit()}}" @keydown.esc="clear">
        <button v-if="input" class="btn-icon small" title="清空搜索" @click="clear"><X :size="16"/></button>
        <kbd v-else>F2</kbd>
        <label class="copies" title="下次扫码件数">×<input type="number" min="1" step="1" v-model.number="multiple" aria-label="扫码件数" @focus="($event.target as HTMLInputElement).select()" @keydown.enter.prevent="focus"></label>
        <button type="button" class="btn-icon" aria-label="查找" @click="submit"><Search :size="19"/></button>
      </div>
      <button class="btn btn-large" @click="emit('weigh')"><Scale :size="19"/>称重<kbd aria-hidden="true">F6</kbd></button>
      <button class="btn-icon keyboard" aria-label="键盘快捷键" @click="emit('help')"><Keyboard :size="21"/></button>
    </header>
    <div class="filters" v-if="!code">
      <div class="sections" ref="section">
        <button :aria-pressed="!active" @click="use()">全部</button>
        <button v-for="r in groups" :key="r.name" :aria-pressed="group===r.name" @click="use(r.name,'group')">{{ r.name }}</button>
        <button v-for="name in sections" :key="name" :aria-pressed="category===name" @click="use(name)">{{ name }}</button>
      </div>
      <button class="more" @click="pick=true"><Boxes :size="16"/>分类<ChevronDown :size="14"/></button>
    </div>
    <div v-else class="filters">
      <div class="row-tight grow shrink"><Search :size="16"/><span class="truncate">{{ code }}</span><span class="subtle nowrap">· {{ numeric(total) }} 项</span></div>
      <button class="btn-link" @click="clear">退出搜索</button>
    </div>
    <div class="products" ref="frame">
      <AsyncState :loading="loading" :error="error" :empty="!total" :label="tip" @retry="refresh">
        <div :class="grid?'cards':'rows'">
          <article v-for="({item:r,picture,ink,amount}) in cards" :key="r.sku" :class="{added:!!amount}">
            <button class="product" :aria-label="'加入'+r.name" :title="r.name+'　'+r.sku+' · '+r.size+'　库存 '+qty(r.stock_milli)+r.unit" @click="choose(r)">
              <span class="art" :style="{color:ink}">
                <svg v-if="picture" viewBox="0 0 56 64" aria-hidden="true"><use :href="'#'+picture"/></svg>
                <span v-else class="blank"><Package :size="25"/><small>{{ r.category }}</small></span>
              </span>
              <span class="name">{{ r.name }}</span>
              <span class="size">{{ r.size }}<span v-if="!grid">　·　{{ r.sku }}</span></span>
              <span class="selling"><strong>{{ money(r.price,currency,true) }}</strong><small>/{{ r.unit }}</small></span>
              <span v-if="r.stock_milli<=0" class="status">售罄</span>
              <span v-else-if="amount" class="count">{{ qty(amount) }}</span>
              <Scale v-else-if="r.weighted" class="weight" :size="15"/>
            </button>
            <button class="info" :aria-label="r.sku+'商品信息'" title="商品条码与单位" @click="emit('open',r)"><Barcode :size="16"/></button>
          </article>
        </div>
      </AsyncState>
    </div>
    <footer>
      <button class="btn-icon" :aria-label="grid?'列表模式':'平铺模式'" @click="grid=!grid">
        <List v-if="grid" :size="20"/><Grid2x2 v-else :size="18"/>
      </button>
      <span v-if="!scans">{{ numeric(total) }} 个商品</span><span v-else class="accent">读码中 · {{ scans }}</span>
      <span class="grow"/>
      <button class="btn btn-small" aria-label="上一页商品" :disabled="page<=1" @click="page--"><ChevronLeft :size="18"/></button>
      <span class="page">{{ page }} / {{ numeric(pages) }}</span>
      <button class="btn btn-small" aria-label="下一页商品" :disabled="page>=pages" @click="page++"><ChevronRight :size="18"/></button>
    </footer>
    <Modal v-if="pick" title="商品分类" @close="pick=false">
      <div class="department-list">
        <button class="btn" @click="use()">全部商品<Check v-if="!active" :size="16"/></button>
        <button v-for="g in groups" :key="g.name" class="btn" @click="use(g.name,'group')">{{ g.name }}<Check v-if="group===g.name" :size="16"/></button>
        <button v-for="r in departments" :key="r" class="btn" @click="use(r)">
          <span :style="{background:departmentInk[r]}"/>{{ r }}<Check v-if="category===r" :size="16"/>
        </button>
      </div>
    </Modal>
  </section>
</template>

<style scoped>
.shelf { display:flex; flex-direction:column; min-width:0; min-height:0 }
header { display:flex; align-items:center; gap:9px }
.entry { flex:1; display:flex; align-items:center; padding:0 6px 0 14px; color:var(--quiet); border:1px solid var(--field); border-radius:var(--radius); background:white; min-width:0 }
.entry:focus-within { border-color:var(--sea); box-shadow:0 0 0 3px rgb(10 119 113 / 8%); color:var(--port) }
.entry input[type=text],.entry input[type=number] { box-shadow:none!important; border:0; background:none; padding:0 10px; min-height:44px; font-size:16px }
.entry input[type=text] { flex:1; width:0 }
.entry .copies { display:flex; align-items:center; margin-left:10px; padding-left:10px; border-left:1px solid var(--rule) }
.entry input[type=number] { width:57px; min-height:25px; padding-right:0 }
.filters { display:flex; align-items:stretch; margin:13px 0; gap:6px; min-height:36px }
.sections { display:flex; flex:1; align-items:stretch; gap:3px; min-width:0; overflow-x:auto; scrollbar-width:none; position:relative }
.filters button { padding-inline:11px; white-space:nowrap; color:var(--text); font-weight:var(--medium) }
.filters button:hover { background:#e3eced }
.filters button[aria-pressed=true] { background:var(--dock); color:white }
.more { display:flex; align-items:center; justify-content:center; gap:6px; background:#e6edef }
.products { container-type:size; overflow-y:auto; flex:1; min-height:0; padding:3px; margin:-3px; scrollbar-width:thin; scrollbar-color:#b5c9cd transparent }
.cards,.rows { display:grid; gap:10px }
.cards { grid-template-columns:repeat(4,minmax(0,1fr)); grid-auto-rows:clamp(115px,calc((100cqh - 40px) / 5),148px); align-content:start }
article { position:relative; border-radius:9px; border:1px solid var(--line); background:#fff; transition:border-color .15s,background .15s; min-width:0; overflow:hidden }
article:hover { border-color:#6da6a9; background:#fcfefd }
article.added { border-color:#77b8b0; box-shadow:inset 0 -3px 0 #83c7b5 }
.product { width:100%; padding:12px 13px; height:100%; text-align:left; display:grid; align-items:center; gap:2px 8px }
.product:focus-visible { outline-offset:-3px }
.product:active { background:var(--mist) }
.art { grid-area:a; display:grid; place-items:center; align-self:center; pointer-events:none }
.art svg:not(.lucide) { width:46px; height:53px }
.blank { display:grid; justify-items:center; gap:2px }
.blank small { font-size:10px }
.name { grid-area:t; color:var(--ink); font-size:15px; font-weight:var(--strong); line-height:1.42 }
.size { grid-area:s; color:var(--quiet); font-size:12px }
.selling { grid-area:p; display:flex; align-items:baseline; gap:4px; white-space:nowrap }
.selling strong { font:600 19px/1.25 var(--font-number); color:var(--port); letter-spacing:-.025em }
.selling small { font-size:12px; color:var(--quiet) }
.count,.status,.weight { position:absolute; top:0; right:0 }
.count,.status { font:600 12px var(--font-ui); min-width:20px; background:var(--sea); color:white; border-radius:0 7px 0 7px; text-align:center; padding:1px 5px }
.status { background:var(--copper) }
.weight { color:#8a9da3; right:7px; top:8px }
.info { position:absolute; right:6px; bottom:6px; color:#869ca4; display:grid; place-items:center; width:28px; height:28px }
.info:hover,.info:focus-visible { color:var(--ink); background:#e6efef }
.cards .product { grid-template-columns:minmax(0,1fr) 45px; grid-template-areas:'t a' 's a' 'p p'; grid-template-rows:auto auto 26px; gap:2px 6px }
.cards .art { margin-top:5px }
.cards .name { text-wrap:balance; max-height:2.84em; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; align-self:end }
.cards .size { align-self:start; margin-top:2px }
.rows { gap:5px }
.rows .product { grid-template-areas:'a t p' 'a s p'; grid-template-columns:42px 1fr 120px; padding:6px 42px 6px 9px }
.rows .art svg:not(.lucide) { width:35px; height:40px }
.rows .selling { justify-content:end }
.rows .info { bottom:8px }
footer { display:flex; gap:12px; align-items:center; margin-top:10px; font-size:13px; color:var(--quiet) }
.page { min-width:54px; text-align:center; font:500 14px var(--font-number) }
.department-list { display:grid; grid-template-columns:repeat(auto-fit,minmax(135px,1fr)); gap:10px }
.department-list button { justify-content:flex-start; min-height:42px }
.department-list button span { width:9px; height:9px; border-radius:50% }
@media (min-width:1680px) {
  .cards { grid-template-columns:repeat(5,minmax(0,1fr)); gap:13px; grid-auto-rows:clamp(120px,calc((100cqh - 39px) / 4),183px) }
  .cards .product { grid-template-columns:minmax(0,1fr) 64px; padding:16px }
  .art svg:not(.lucide) { width:58px; height:65px }
  .name { font-size:17px }
}
@container (height < 615px) {
  .cards { gap:10px; grid-auto-rows:clamp(101px,calc((100cqh - 30px) / 4),146px) }
}
@container (height < 481px) {
  .cards .product { padding:8px 10px; grid-template-columns:minmax(0,1fr) 39px; gap:0 5px; grid-template-rows:auto auto 23px }
  .cards .name { font-size:14px }
  .cards .selling strong { font-size:18px }
  .cards .art svg:not(.lucide) { width:40px; height:46px }
}
@media (max-width:1240px) {
  .keyboard,.entry kbd { display:none }
  .cards { grid-template-columns:repeat(3,minmax(0,1fr)) }
  .filters { margin:10px 0 }
}
@media (max-width:1020px) {
  header .btn-large kbd,.entry .copies { display:none }
  .cards { grid-template-columns:repeat(2,minmax(0,1fr)) }
}
@media (max-width:840px) and (min-width:580px) {
  .cards { grid-template-columns:repeat(3,minmax(0,1fr)) }
}
@media (max-width:575px) {
  header { gap:6px }
  .cards { gap:8px }
  @container (height < 615px) {
    .cards { grid-auto-rows:clamp(101px,calc((100cqh - 24px) / 4),147px) }
  }
  .product { padding:11px }
  .filters button { padding-inline:8px }
  .entry { padding-left:9px }
  .entry input[type=text] { font-size:15px; padding-inline:7px }
  header .btn-large { padding-inline:11px }
  .rows .product { grid-template-columns:36px minmax(0,1fr) 80px }
}
</style>
