<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { Printer,RefreshCw,ScanLine } from 'lucide-vue-next'
import { doc,get,post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import {
  type Batch,type Assignment,type Task,type Shortage,type Alternate,type WaveOrder,
  waveAction,warehouseSite,batchStates,taskStates,orderStates,toteStates,transports,
} from '@/core/waves'
import { type OrderInfo,sections } from '@/core/commerce'
import { notify,useAction } from '@/core/notices'
import { printSheets } from '@/core/paper'
import { operator,depot,storeName } from '@/core/station'
import { stamp,qty,ratio } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import StepQty from '@/shared/StepQty.vue'
import TotePanel from './TotePanel.vue'

const props=defineProps<{id:string;store:string}>()
const emit=defineEmits<{changed:[];close:[]}>()
const path=doc('picking/waves',props.id)
const {data:batch,error,loading,refresh}=useRead<Batch>(path,warehouseSite(props.store))
const {working,reason,perform}=useAction()
const action=ref('')
const view=ref('areas')
const zone=ref('')
const selected=shallowRef<Assignment>()
const shortage=shallowRef<Shortage>()
const order=shallowRef<WaveOrder>()
const area=shallowRef<Task>()
const tote=ref('')
const picker=ref('')
const device=ref('')
const barcode=ref('')
const quantity=ref(1000)
const route=ref('returned')
const lot=ref('')
const note=ref('')
const code=ref('')
const point=ref('')
const courier=ref('')
const tracking=ref('')
const shelf=ref('')
const {data:swap,loading:fetching,error:swapError,refresh:retrieve}=useRead<Alternate>(
  ()=>doc('picking/shortages',shortage.value?.id||''),warehouseSite(props.store),()=>action.value==='resolve')
const current=computed(()=>batch.value?.tasks.find(x=>x.section===zone.value))
const live=computed(()=>batch.value?.state==='active')
const open=computed(()=>live.value||batch.value?.state==='released')
const mutable=computed(()=>open.value||batch.value?.state==='planned')
const activeLines=computed(()=>batch.value?.lines.filter(l=>l.handover!=='dropped'&&(!zone.value||l.section===zone.value))||[])
const ids=computed(()=>batch.value?.tasks.filter(a=>a.status==='picking').map(a=>a.section)||[])
const reports=computed(()=>batch.value?.shortages.filter(x=>x.state==='open')||[])
const handing=computed(()=>batch.value?.orders.every(o=>o.state==='dropped'||o.state==='sent'))
const names:Record<string,string>={
  release:'下发波次',cancel:'撤销波次',close:'确认结批',drop:'剔除订单',undo:'退回未分货商品',
  short:'登记缺货',assign:'分派任务',scan:'登记实拣',resolve:'处理缺货',send:'出库交接',
}
function work() {
  return waveAction(batch.value?.store_id||props.store)
}
function reset(name:string) {
  reason.value=''
  note.value=''
  action.value=name
}
function start(task:Task) {
  area.value=task
  picker.value=task.operator||operator.value
  device.value=task.badge||''
  reset('assign')
}
function scan(item:Assignment,kind='scan') {
  selected.value=item
  barcode.value=''
  quantity.value=item.pending
  reset(kind)
}
function resolve(item:Shortage) {
  shortage.value=item
  route.value='returned'
  lot.value=''
  reset('resolve')
}
function operate(r:WaveOrder,kind:string) {
  order.value=r
  point.value='一楼服务台'
  courier.value='澄屿同城'
  tracking.value=shelf.value=''
  reset(kind)
}
async function done() {
  action.value=''
  await refresh()
  emit('changed')
}
async function simple(memo:string) {
  await post(path+'/'+action.value,{
    ...work(),reason:memo,order_id:order.value?.order_id,line:selected.value?.id,
  })
  notify(names[action.value]+'完成')
  await done()
}
function execute(endpoint:string,params:object={},keepDialog=false) {
  return perform(async()=>{
    await post(endpoint,{...work(),...params})
    await done()
  },keepDialog)
}
function finish(section:string) {
  execute(path+'/finish-area',{section})
}
function orderPath(o:WaveOrder,op:string) {
  return doc(path+'/orders',o.order_id,op)
}
function check(o:WaveOrder) {
  execute(orderPath(o,'check'))
}
function send() {
  perform(async()=>{
    const o=order.value!
    const result=await post<OrderInfo>(orderPath(o,'send'),{
      ...work(),point:point.value,shelf:shelf.value,tracking:tracking.value||undefined,carrier:o.delivery==='delivery'?courier.value:undefined,
    })
    notify(o.delivery==='pickup'?'已移交自提点':'已发货出库',result.tracking||result.id)
    await done()
  },true)
}
function sorting(o:WaveOrder) {
  execute(path+'/sort',{order_id:o.order_id})
}
function scanItem() {
  execute(path+'/scan',{line:selected.value?.id,barcode:barcode.value||undefined,qty_milli:quantity.value},true)
}
function fastPick() {
  perform(async()=>{
    const value=code.value.trim()
    const item=activeLines.value.find(line=>line.pending&&[line.sku,line.barcode].includes(value))
    if (item?.weighted) {
      scan(item)
      barcode.value=value
    } else {
      await post(path+'/scan',{...work(),section:zone.value||undefined,barcode:value,qty_milli:1000})
      await done()
    }
    code.value=''
  })
}
function assign() {
  zone.value=area.value!.section
  execute(path+'/assign',{section:zone.value,picker:picker.value,device:device.value},true)
}
function replace() {
  execute(doc('picking/shortages',shortage.value!.id,'resolve'),{action:route.value,note:note.value,lot:lot.value||undefined},true)
}
function walk() {
  perform(async()=>{
    const result=await get<{text:string}>(path+'/walk',{...warehouseSite(props.store),section:zone.value})
    printSheets({title:'库区拣货单',receipt:result.text})
  })
}
function remaining(o:WaveOrder) {
  return batch.value?.lines.filter(l=>l.order_id===o.order_id).reduce((n,l)=>n+l.to_sort,0)||0
}
</script>

<template>
  <Modal title="波次作业单" :subtitle="id" size="xl" drawer @close="$emit('close')">
    <template #extra>
      <button class="btn-icon" aria-label="刷新" @click="refresh"><RefreshCw :size="16"/></button>
      <button class="btn" v-if="batch" :disabled="working" @click="walk"><Printer :size="16"/>拣货单</button>
    </template>
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="batch">
        <div class="row-between wrap">
          <h3>{{ batch.label }}　<StateTag :value="batch.state" :terms="batchStates"/></h3>
          <span>{{ depot.name }}　·　{{ storeName(batch.store_id) }}</span>
        </div>
        <div class="gloss">
          {{ batch.owner }}　·　{{ stamp(batch.created_at) }} 建单　·　周转箱限重 {{ qty(batch.capacity) }} kg　{{ batch.note }}
        </div>
        <dl class="ribbon">
          <div><dt>订单</dt><dd>{{ batch.summary.orders }}</dd></div>
          <div><dt>拣货点</dt><dd>{{ batch.summary.bins }}</dd></div>
          <div><dt>总重量（kg）</dt><dd>{{ qty(batch.summary.grams) }}</dd></div>
          <div><dt>已拣</dt><dd>{{ ratio(batch.summary.picked,batch.summary.units) }}%</dd></div>
          <div><dt>已分货</dt><dd>{{ ratio(batch.summary.sorted,batch.summary.units) }}%</dd></div>
        </dl>
        <div class="tabs">
          <button :aria-pressed="view==='areas'" @click="view='areas'">分区拣货</button>
          <button :aria-pressed="view==='totes'" @click="view='totes'">分货与移交</button>
          <button :aria-pressed="view==='short'" @click="view='short'">缺货处理 · {{ reports.length }}</button>
        </div>
        <template v-if="view==='areas'">
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr>
                <th>库区</th><th>拣货人</th><th class="num">订单 / 货位</th><th class="num">已拣 / 应拣</th><th>进度</th><th>操作</th>
              </tr></thead>
              <tbody><tr v-for="t in batch.tasks" :key="t.section">
                <td><button class="btn-link" @click="zone=t.section">{{ t.section }} 区</button></td>
                <td>{{ t.operator||'—' }}<span class="aux">{{ t.badge }}</span></td>
                <td class="num">{{ t.summary.orders }} / {{ t.summary.bins }}</td>
                <td class="num">{{ qty(t.summary.picked) }} / {{ qty(t.summary.units) }}</td>
                <td><StateTag :value="t.status" :terms="taskStates"/></td>
                <td class="fit"><div class="row-buttons" v-if="open&&t.status!=='finished'">
                  <button class="btn-link" @click="start(t)">{{ t.operator?'改派':'分派' }}</button>
                  <button class="btn-link" v-if="live&&!t.summary.remaining" :disabled="working" @click="finish(t.section)">完成本区</button>
                </div></td>
              </tr></tbody>
            </table>
          </div>
          <div class="row-between wrap">
            <select v-model="zone" aria-label="选择库区">
              <option value="">全部库区</option>
              <option v-for="t in batch.tasks" :key="t.section" :value="t.section">{{ t.section }} 区</option>
            </select>
            <span class="gloss" v-if="current?.operator">{{ current.operator }}　{{ current.badge }}</span>
            <form class="row-tight" v-if="live&&ids.length" @submit.prevent="fastPick">
              <input v-model.trim="code" placeholder="扫描条码，整件逐件累加" required>
              <button class="btn" :disabled="working"><ScanLine :size="16"/>扫码</button>
            </form>
          </div>
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr>
                <th>库区 / 货位</th><th>商品 / 批次</th><th>分货位</th><th class="num">应拣</th>
                <th class="num">已拣</th><th class="num">已分</th><th class="stick">操作</th>
              </tr></thead>
              <tbody><tr v-for="l in activeLines" :key="l.id">
                <td class="mono">{{ l.bin }}<span class="aux">{{ l.section }} 区</span></td>
                <td>
                  <strong class="main-item">{{ l.name }}</strong><span class="aux">{{ l.sku }}　{{ l.batch }}</span>
                  <span v-if="l.memo" class="aux">{{ l.memo }}</span>
                </td>
                <td>{{ l.lane }}<span class="aux">{{ sections[l.storage] }}</span></td>
                <td class="num">{{ qty(l.quantity) }} {{ l.unit }}</td><td class="num weight">{{ qty(l.picked) }}</td>
                <td class="num">{{ qty(l.sorted) }}</td>
                <td class="stick fit">
                  <div v-if="live&&ids.includes(l.section)" class="row-buttons">
                    <button v-if="l.pending" class="btn-link" @click="scan(l)">实拣</button>
                    <button v-if="l.pending" class="btn-link" @click="scan(l,'short')">缺货</button>
                    <button v-if="l.to_sort" class="btn-link" @click="scan(l,'undo')">退回</button>
                  </div>
                </td>
              </tr></tbody>
            </table>
          </div>
        </template>
        <template v-if="view==='totes'">
          <div class="surface" v-for="o in batch.orders" :key="o.order_id">
            <div class="tools">
              <strong>{{ o.lane }}</strong><DocRef :code="o.order_id"/><StateTag :value="o.state" :terms="orderStates"/>
              <span>{{ transports[o.delivery] }} · {{ o.recipient }}</span>
              <span class="grow"/>
              <button class="btn-link negative" v-if="mutable&&['open','checking'].includes(o.state)" @click="operate(o,'drop')">剔除</button>
              <template v-if="live">
                <button v-if="remaining(o)>0" class="btn btn-small" :disabled="working" @click="sorting(o)">按温区分货</button>
                <button v-if="o.state==='checking'" class="btn btn-small" :disabled="working" @click="check(o)">复核交接</button>
                <button v-if="o.state==='ready'" class="btn-primary btn-small" @click="operate(o,'send')">出库交接</button>
              </template>
            </div>
            <div class="tote-list">
              <p class="gloss">
                {{ o.address }}　{{ o.starts }}{{ o.ends?'–'+o.ends:'' }}　{{ qty(o.gross_grams) }} kg
                {{ o.remarks }}　{{ o.checked_by?o.checked_by+' 已复核':'' }}
              </p>
              <div class="row-between wrap" v-for="box in batch.totes.filter(t=>t.order_id===o.order_id)" :key="box.id">
                <div class="row-tight wrap">
                  <strong>{{ box.label }}</strong><span>{{ sections[box.storage] }}</span>
                  <StateTag :value="box.state" :terms="toteStates"/><span class="mono">{{ box.scan_code }}</span>
                  <span v-if="box.weight" class="gloss">{{ box.weight }} g</span>
                </div>
                <button class="btn-link" @click="tote=box.id">{{ box.state==='open'?'称重封签':'箱内明细' }}</button>
              </div>
            </div>
          </div>
        </template>
        <template v-if="view==='short'">
          <div v-if="!batch.shortages.length" class="empty-state">没有缺货记录</div>
          <div v-for="s in batch.shortages" :key="s.id" class="stack-tight">
            <div class="row-between">
              <strong>{{ s.bin }} · {{ s.sku }}　缺 {{ qty(s.missing) }}</strong>
              <button class="btn" v-if="s.state==='open'" @click="resolve(s)">处理缺货</button>
              <StateTag v-else :value="s.state"/>
            </div>
            <span>{{ s.requester }}　{{ s.reason }}　{{ s.note }}</span>
            <span class="gloss">{{ s.id }}　{{ s.order_id }}</span>
          </div>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn-link negative" v-if="mutable" @click="reset('cancel')">撤销波次</button>
      <span class="grow"/>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button class="btn-primary" v-if="batch?.state==='planned'" @click="reset('release')">下发波次</button>
      <button class="btn-primary" v-else-if="open&&handing" @click="reset('close')">完成结批</button>
      <button class="btn-primary" v-else-if="live&&view==='areas'" @click="view='totes'">前往分货台</button>
    </template>
  </Modal>
  <TotePanel v-if="tote" :id="tote" :store @close="tote=''" @changed="done"/>
  <Ask v-if="['release','cancel','close','drop','undo','short'].includes(action)" :title="names[action]" :submit="names[action]"
    :subtitle="id" :operation="simple" :danger="['cancel','drop'].includes(action)"
    :memo="['release','close'].includes(action)?undefined:'操作原因'" @close="action=''">
    <p v-if="action==='release'">将本波次 {{ batch?.summary.orders }} 张订单按库区分派。</p>
    <p v-if="action==='drop'">{{ order?.order_id }} 回到待编排清单。</p>
    <p v-if="action==='undo'">{{ selected?.name }}　退回 {{ qty(selected?.to_sort) }} {{ selected?.unit }}</p>
    <p v-if="action==='short'">{{ selected?.name }}　缺少 {{ qty(selected?.pending) }} {{ selected?.unit }}</p>
  </Ask>
  <Modal v-if="action==='assign'" :title="'分派 '+area?.section+' 区任务'" submit="分派任务" size="sm" :pending="working" :error="reason"
    @submit="assign" @close="action=''">
    <div class="stack">
      <label class="field">拣货人<input v-model.trim="picker" required autofocus></label>
      <label class="field">手持终端编号<input v-model.trim="device"></label>
    </div>
  </Modal>
  <Modal v-if="action==='scan'&&selected" title="登记实拣" :subtitle="selected.bin+' · '+selected.batch" submit="确认拣货"
    :pending="working" :error="reason" size="sm" @submit="scanItem" @close="action=''">
    <div class="stack">
      <div class="row-between"><strong>{{ selected.name }}</strong><span>{{ selected.sku }}</span></div>
      <p class="gloss">分货位 {{ selected.lane }}　·　{{ selected.order_id }}</p>
      <label class="field">条码复核<input v-model.trim="barcode" :placeholder="selected.barcode" autofocus></label>
      <div class="row-between">
        <span>实拣（{{ selected.unit }}）</span>
        <StepQty v-model="quantity" :max="selected.pending" :weighted="!!selected.weighted"/>
      </div>
    </div>
  </Modal>
  <Modal v-if="action==='resolve'" title="处理缺货" :subtitle="shortage?.id" submit="登记处理结论" :pending="working" :error="reason"
    @submit="replace" @close="action=''">
    <AsyncState :loading="fetching" :error="swapError" @retry="retrieve">
      <div class="stack">
        <label class="field">处理方式
          <select v-model="route">
            <option value="returned">已原位补齐</option>
            <option value="alternate">改用其他批次</option><option value="reassign">剔除订单后转交</option>
          </select>
        </label>
        <label v-if="route==='alternate'" class="field">可用批次
          <select v-model="lot" required>
            <option value="">选择能够满足缺货量的批次</option>
            <option v-for="entry in swap?.alternatives" :value="entry.id" :key="entry.id">
              {{ entry.bin }} · {{ entry.batch }} · 可用 {{ qty(entry.usable) }}
            </option>
          </select>
        </label>
        <label class="field">处理意见<textarea rows="2" v-model.trim="note" required/></label>
      </div>
    </AsyncState>
  </Modal>
  <Modal v-if="action==='send'&&order" title="出库交接" :subtitle="order.order_id" submit="确认移交" :pending="working" :error="reason"
    @submit="send" @close="action=''">
    <div class="stack">
      <p>{{ order.lane }}　{{ order.recipient }}　{{ order.address }}</p>
      <template v-if="order.delivery==='pickup'">
        <label class="field">自提点<input v-model.trim="point" required></label>
        <label class="field">暂存货位<input v-model.trim="shelf"></label>
      </template>
      <template v-else>
        <label class="field">承运人<input v-model.trim="courier" required></label>
        <label class="field">运单号<input v-model.trim="tracking" placeholder="留空自动生成"></label>
      </template>
    </div>
  </Modal>
</template>

<style scoped>
.ribbon { background:var(--light); border-radius:8px }
.tote-list { display:grid; gap:10px; padding:12px var(--space) }
</style>
