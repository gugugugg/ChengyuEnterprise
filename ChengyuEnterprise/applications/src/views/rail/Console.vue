<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { FileInput, ListChecks, Plus, RefreshCw, Send, Tags, Unplug } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { useAction, notify } from '@/core/notices'
import { currency, shop, storeShort, today } from '@/core/station'
import { stamp } from '@/core/format'
import {
  inspections, sources, states, type Control, type Floor, type Box, type Order, type Plan, type Walk,
} from '@/core/rail'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import Chamber from './Chamber.vue'
import Rack from './Rack.vue'
import Composer from './Composer.vue'
import Punch from './Punch.vue'
import Book from './Book.vue'
import Walkthrough from './Walkthrough.vue'
import StartWalk from './StartWalk.vue'
import Tray from './Tray.vue'

const jump=useJump()
const tab=ref('panel')
const code=ref(jump.read('panel'))
const order=ref(jump.read('order'))
const survey=ref(jump.read('survey'))
const panel=ref('')
const dialog=ref('')
const amend=ref<Box>()
const addresses=ref<number[]>([])
const stage=ref('')
const day=ref('')
const origin=ref('')
const product=ref('')
const pending=ref(false)
const cycle=ref('')
const {working,perform}=useAction()
const control=useRead<Control>('rail/control',current())
const layout=useRead<Floor>('floor',current())
const panels=computed(()=>control.data.value?.rows||[])
const planDay=ref(today.value)
const plan=useRead<Plan>('rail/control/plan',current(()=>({day:planDay.value})),()=>tab.value==='plan')
const orders=useList<Order>('rail/orders',current(()=>({
  day:day.value,status:stage.value,origin:origin.value,sku:product.value,panel:panel.value,
})),{enabled:()=>tab.value==='orders'})
const walks=useList<Walk>('rail/surveys',current(()=>({
  panel:panel.value,status:pending.value?'open':'',
})),{enabled:()=>tab.value==='walks'})
const rack=ref<InstanceType<typeof Rack>>()
const tray=ref<InstanceType<typeof Tray>>()
const tabs={panel:'营业夹条',plan:'换签清单',orders:'编版簿',walks:'巡签簿',tray:'下发回条'}
const totals=computed(()=>control.data.value?.totals)
watch(panels,rows=>{
  if(rows.length&&!rows.some(r=>r.code===code.value))code.value=rows[0].code
})
function edit(box?:Box){
  amend.value=box
  dialog.value='box'
}
function request(name:string,slots:number[]=[]){
  addresses.value=slots
  dialog.value=name
}
function refresh(){
  control.refresh()
  rack.value?.refresh()
  tray.value?.refresh()
  if(tab.value==='plan')plan.refresh()
  if(tab.value==='orders')orders.refresh()
  if(tab.value==='walks')walks.refresh()
}
function openPanel(id:string){
  dialog.value=''
  code.value=id
  tab.value='panel'
  refresh()
}
function stored(id:string) {
  dialog.value=''
  order.value=id
  refresh()
}
function started(id:string) {
  dialog.value=''
  survey.value=id
  refresh()
}
function group(name:string){
  panel.value=code.value
  tab.value=name
}
function prepare(id:string,items:number[]){
  code.value=id
  request('editor',items)
}
function batch(){
  perform(async()=>{
    const out=await issue<{booklets:number}>('rail/control/publish',{day:planDay.value})
    notify('已按货架分批编版',out.booklets+' 个控制盒')
    panel.value=''
    stage.value='draft'
    origin.value=''
    product.value=''
    orders.search.value=''
    day.value=planDay.value
    tab.value='orders'
    refresh()
  })
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div>
        <h1>货架价签</h1>
        <p>{{storeShort(shop)}}　/　{{currency}}　·　{{today}}　{{panels.length}} 个控制盒
          <template v-if="totals">　{{totals.sockets||0}} 个在用签位</template>
        </p>
      </div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="edit()"><Plus :size="16"/>接入货架</button>
        <template v-if="code&&tab==='panel'">
          <button class="btn" @click="request('punch')"><FileInput :size="16"/>制卡室</button>
          <button class="btn" @click="request('walk')"><ListChecks :size="16"/>发起巡签</button>
          <button class="btn-primary" @click="request('editor')"><Tags :size="16"/>编制价签</button>
        </template>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(label,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">
          {{label}}
          <span v-if="k==='tray'&&totals?.awaiting">{{totals.awaiting}}</span>
          <span v-if="k==='walks'&&totals?.differences">{{totals.differences}}</span>
        </button>
      </nav>
      <template v-if="tab==='panel'">
        <AsyncState :loading="control.loading.value&&!panels.length" :error="control.error.value"
          @retry="control.refresh">
          <div v-if="!panels.length" class="fitting">
            <div class="panel-art" aria-hidden="true">
              <div v-for="n in 3" :key="n"><i/><i/><i/><i/></div>
            </div>
            <div class="start">
              <h2>接入第一排夹条</h2>
              <p>可直接沿用楼面陈列顺序。选择货架，填写控制盒编号和第一个签位，再按实物核对装签清单。</p>
              <button class="btn-primary" @click="edit()"><Unplug :size="16"/>登记控制盒</button>
            </div>
          </div>
          <div v-else class="controls">
            <div class="directory" aria-label="控制盒目录">
              <button v-for="p in panels" :key="p.code" :aria-pressed="p.code===code" @click="code=p.code">
                <span><i :class="{offline:!p.connected}"/>{{p.name}}</span>
                <small>{{p.code}} · {{p.fixture||'独立'}}　{{p.sockets}} 签</small>
                <small v-if="p.awaiting||p.battery_low||p.blanks" class="warn">
                  <span v-if="p.blanks">{{p.blanks}} 空白　</span>
                  <span v-if="p.awaiting">{{p.awaiting}} 待领　</span>
                  <span v-if="p.battery_low">{{p.battery_low}} 低电量</span>
                </small>
              </button>
            </div>
            <Rack v-if="code" :key="code" ref="rack" :code="code" @change="control.refresh"
              @settings="edit" @open="order=$event" @edit="request('editor',$event)"
              @inspect="request('walk',$event)" @group="group"/>
          </div>
        </AsyncState>
      </template>
      <template v-if="tab==='plan'">
        <div class="tools">
          <label class="row-tight">营业日<input v-model="planDay" type="date"></label>
          <p class="subtle" v-if="plan.data.value">按商品现价比对　应换 {{plan.data.value.total}} 张</p>
          <span class="grow"/>
          <button class="btn-primary" :disabled="working||!plan.data.value?.total" @click="batch">
            <Send :size="15"/>按架编版
          </button>
        </div>
        <AsyncState :loading="plan.loading.value" :error="plan.error.value" @retry="plan.refresh"
          :empty="!plan.data.value?.items.length" label="未查到在用货架">
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>控制盒</th><th>应换</th><th>涉及品种</th><th>换价</th><th>签位</th><th/></tr></thead>
              <tbody><tr v-for="r in plan.data.value?.items" :key="r.panel">
                <td><button class="btn-link" @click="openPanel(r.panel)">{{r.panel}}</button></td>
                <td>{{r.pieces}}</td><td>{{r.products}}</td><td>{{r.prices}}</td>
                <td class="locations">{{r.error||r.addresses.slice(0,10).join('、')}}{{r.addresses?.length>10?' …':''}}</td>
                <td><button class="btn-link" v-if="r.pieces" @click="prepare(r.panel,r.addresses)">审样</button></td>
              </tr></tbody>
            </table>
          </div>
        </AsyncState>
      </template>
      <template v-else-if="tab!=='panel'">
        <div class="tools">
          <select aria-label="控制盒" v-model="panel">
            <option value="">全部控制盒</option>
            <option v-for="p in panels" :key="p.code" :value="p.code">{{p.code}} · {{p.name}}</option>
          </select>
          <template v-if="tab==='orders'">
            <SearchInput v-model="orders.search.value" placeholder="单号、换签主题、文件" @submit="orders.find"/>
            <select aria-label="复核进度" v-model="stage">
              <option value="">全部进度</option>
              <option v-for="s in ['draft','approved','returned','cancelled','on_air','partial','completed','withdrawn']"
                :key="s" :value="s">{{states[s][0]}}</option>
            </select>
            <select aria-label="制单类型" v-model="origin">
              <option value="">全部类型</option>
              <option v-for="(label,k) in sources" :key="k" :value="k">{{label}}</option>
            </select>
            <input v-model.trim.lazy="product" placeholder="指定货号" aria-label="货号" size="11">
            <input type="date" v-model="day" aria-label="营业日">
          </template>
          <label class="row-tight" v-if="tab==='walks'"><input type="checkbox" v-model="pending">只看未交回</label>
        </div>
        <RecordSet v-if="tab==='orders'" :source="orders" label="未查到价签编版单">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>换签主题</th><th>控制盒</th><th>营业日</th><th>编制</th><th>核准人</th>
                <th class="num">签 / 换价</th><th class="num">已写</th><th>进度</th><th/></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><button class="btn-link" @click="order=r.id">{{r.title}}</button>
                  <p class="subtle">{{r.id}}</p></td>
                <td>{{r.panel}} · 第 {{r.generation}} 版<p class="subtle">{{sources[r.origin]||r.origin}}</p></td>
                <td>{{r.day}}</td><td>{{r.issuer}}<p class="subtle">{{stamp(r.compiled)}}</p></td>
                <td>{{r.signer||'—'}}</td><td class="num">{{r.pieces}} / {{r.price_changes}}</td>
                <td class="num">{{r.successes}}</td>
                <td><StateTag :value="r.status" :terms="states"/></td>
                <td><button class="btn-link" @click="order=r.id">查看</button></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
        <RecordSet v-if="tab==='walks'" :source="walks" label="未查到巡签单">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>巡签单</th><th>控制盒</th><th>巡签人</th><th>营业日</th><th>已巡</th>
                <th>未巡</th><th>待核差异</th><th>签回</th><th/></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><button class="btn-link" @click="survey=r.id">{{r.purpose}}</button>
                  <p class="subtle">{{r.id}}</p></td>
                <td>{{r.panel}} · {{r.fixture||'独立'}}</td>
                <td>{{r.operator}}<p class="subtle">{{stamp(r.opened)}}</p></td><td>{{r.business_day}}</td>
                <td>{{r.inspected}}</td><td>{{r.skipped}}</td><td :class="{warn:r.differences}">{{r.differences}}</td>
                <td>{{r.signer||'—'}} <StateTag :value="r.status" :terms="inspections"/></td>
                <td><button class="btn-link" @click="survey=r.id">查看</button></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
        <Tray v-if="tab==='tray'" ref="tray" :panel="panel" @open="stored" @selected="cycle=$event"/>
      </template>
    </div>
    <Chamber v-if="dialog==='box'" :box="amend" :floor="layout.data.value" @close="dialog=''" @save="openPanel"/>
    <Composer v-if="dialog==='editor'" :panel="code" :addresses="addresses"
      :day="tab==='plan'?planDay:today" @close="dialog=''" @save="stored"/>
    <Punch v-if="dialog==='punch'" :panel="code" @close="dialog=''" @save="stored"/>
    <StartWalk v-if="dialog==='walk'" :panel="code" :addresses="addresses" @close="dialog=''" @start="started"/>
    <Walkthrough v-if="survey" :id="survey" @open="stored" @change="refresh" @close="survey=''"/>
    <Book v-if="order" :key="order" :id="order" :batch="cycle" @change="refresh" @open="stored"
      @close="order='';cycle=''"/>
  </section>
</template>

<style scoped>
.controls { display:grid;grid-template-columns:minmax(168px,19%) minmax(0,1fr);min-height:398px }
.directory { border-right:1px solid var(--line);padding:10px;display:flex;flex-direction:column;gap:4px }
.directory button { text-align:left;display:grid;gap:4px;padding:11px 12px;border-radius:6px;color:var(--ink) }
.directory button:hover { background:var(--hover) }
.directory button[aria-pressed=true] { background:var(--mist);color:var(--port);box-shadow:inset 3px 0 var(--sea) }
.directory button>span { font-weight:var(--strong) }
.directory i { display:inline-block;margin-right:7px;width:7px;height:7px;border-radius:50%;background:var(--sea) }
.directory .offline { background:var(--muted) }
.directory small { color:var(--quiet);padding-left:14px }
.warn,.directory small.warn { color:var(--copper-dark) }
.locations { white-space:normal;max-width:380px }
.fitting { display:flex;align-items:center;justify-content:center;gap:42px;min-height:355px;padding:32px }
.start { max-width:332px;display:grid;gap:12px;justify-items:start }
.start p { color:var(--quiet);line-height:1.8;margin-bottom:6px }
.panel-art { perspective:560px;display:grid;gap:10px;transform:rotate(-5deg) skew(-5deg) }
.panel-art div { display:flex;gap:6px;padding:0 6px 3px;border-bottom:4px solid #a7cbc8 }
.panel-art i { width:31px;height:25px;border-radius:3px;background:#e5efed;border:2px solid #bbd4d1 }
.panel-art i::after { content:"";display:block;margin:6px 4px;border-top:2px solid #aacbc6;border-bottom:4px solid #aacbc6;height:3px }
.panel-art div:nth-child(2) i:nth-child(3) { border-color:var(--sea);background:var(--foam) }
.panel-art div:nth-child(2) i:nth-child(3)::after { border-color:var(--sea) }
@media(max-width:930px) {
  .controls { display:block }
  .directory { flex-direction:row;overflow:auto;border:0;border-bottom:1px solid var(--line) }
  .directory button { min-width:156px }
  .panel-art { display:none }
}
</style>
