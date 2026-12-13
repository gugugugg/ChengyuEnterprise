<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { Printer,RefreshCw,Truck } from 'lucide-vue-next'
import { command } from '@/core/commerce'
import { type RouteInfo,type Station,runStates,stopStates,loadStates } from '@/core/delivery'
import { useRead } from '@/core/lists'
import { printSheets } from '@/core/paper'
import { storeCurrency } from '@/core/station'
import { amountStep,toMinor,qty,stamp,milli,timeOf } from '@/core/format'
import { post,doc,get } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RoutePreview from './RoutePreview.vue'

const props=defineProps<{id:string;store:string}>()
const emit=defineEmits<{changed:[];close:[]}>()
const path=doc('delivery/rounds',props.id)
const params={store_id:props.store}
const unit=storeCurrency(props.store)
const {data:r,error,loading,refresh}=useRead<RouteInfo>(path,params)
const {working,perform,reason}=useAction()
const view=ref('stops')
const action=ref('')
const scan=ref('')
const box=ref('')
const stop=shallowRef<Station>()
const choice=ref<string[]>([])
const recipient=ref('')
const relation=ref('本人')
const condition=ref('完好')
const place=ref('')
const paid=ref<number|string>('')
const notes=ref('')
const meters=ref<number|string>('')
const begin=computed(()=>r.value&&['scheduled','loading'].includes(r.value.state))
const travelling=computed(()=>r.value?.state==='transit')
const done=computed(()=>r.value?.stops.every(s=>['delivered','exception'].includes(s.status)))
const loaded=computed(()=>r.value?.boxes.filter(b=>b.load_state==='loaded').length||0)
const stationBoxes=computed(()=>r.value?.boxes.filter(b=>b.stop_id===stop.value?.id&&b.load_state==='loaded')||[])
const names:Record<string,string>={load:'确认整车装载',unload:'卸下周转箱',cancel:'取消车班',depart:'确认发车',incident:'登记配送异常'}
async function update() {
  await refresh()
  emit('changed')
  action.value=''
}
function print() {
  perform(async()=>{
    const result=await get<{text:string}>(path+'/manifest',params)
    printSheets({title:'装车清单',receipt:result.text})
  })
}
function postTrip(op:string,args:object={},modal=false) {
  return perform(async()=>{
    await post(path+'/'+op,{...command(props.store),...args})
    scan.value=''
    await update()
  },modal)
}
function depart() {
  if (!loaded.value) view.value='boxes'
  else action.value='depart'
}
async function settle(reason:string) {
  const step=action.value
  const destination=step==='incident'?doc('delivery/stops',stop.value!.id,'incident'):path+'/'+step
  await post(destination,{...command(props.store),reason,boxes:step==='unload'?[box.value]:undefined})
  if (step==='depart') view.value='stops'
  notify(names[step]+'已办理')
  await update()
}
function visit(s:Station,kind:string) {
  reason.value=''
  stop.value=s
  action.value=kind
  choice.value=stationBoxes.value.map(b=>b.id)
  recipient.value=s.customer
  relation.value='本人'
  condition.value='完好'
  paid.value=place.value=notes.value=''
}
function arrive(id:string) {
  perform(async()=>{
    await post(doc('delivery/stops',id,'arrive'),command(props.store))
    await update()
  })
}
function sign() {
  perform(async()=>{
    await post(doc('delivery/stops',stop.value!.id,'sign'),{
      ...command(props.store),boxes:choice.value,recipient:recipient.value,relation:relation.value,condition:condition.value,
      place:place.value,cash:toMinor(paid.value,unit),remarks:notes.value,
    })
    notify('签收已登记',stop.value?.customer)
    await update()
  },true)
}
function finish() {
  postTrip('finish',{meters:meters.value===''?undefined:milli(meters.value)},true)
}
</script>

<template>
  <Modal title="配送车班" :subtitle="id" size="xl" drawer @close="$emit('close')">
    <template #extra>
      <button class="btn-icon" aria-label="刷新车班" @click="refresh"><RefreshCw :size="17"/></button>
      <button class="btn btn-small" :disabled="working" @click="print"><Printer :size="16"/>装车清单</button>
    </template>
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="r.state" :terms="runStates"/>
            <strong>{{ r.name }}</strong><span>{{ r.carrier_name }}</span>
          </div>
          <DocRef :code="r.manifest" label="装车清单号"/>
        </div>
        <RoutePreview :data="r" :stops="r.stops"/>
        <div class="notch row-between wrap" v-if="r.started">
          <span>{{ stamp(r.started) }} 发车　{{ r.finished?stamp(r.finished)+' 归队':'' }}</span>
          <span>已送达 {{ r.delivered }} 站　异常 {{ r.issues }} 站</span>
          <span v-if="r.actual_meters!=null">实际里程 {{ qty(r.actual_meters) }} km</span>
        </div>
        <div class="tabs">
          <button :aria-pressed="view==='stops'" @click="view='stops'">停靠与签收 · {{ r.stops.length }}</button>
          <button :aria-pressed="view==='boxes'" @click="view='boxes'">装车清单 · {{ r.boxes.length }}</button>
        </div>
        <template v-if="view==='boxes'">
          <div class="row-between wrap" v-if="begin">
            <form class="row-tight" @submit.prevent="postTrip('load',{scan})">
              <input v-model.trim="scan" placeholder="箱号、封签或装车号" required>
              <button class="btn" :disabled="working">扫码装车</button>
            </form>
            <strong>已装 {{ loaded }} / {{ r.boxes.length }} 箱</strong>
          </div>
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr>
                <th>顺序</th><th>箱号 / 装车号</th><th>温区 / 封签</th><th class="num">重量（kg）</th>
                <th>状态</th><th class="stick" v-if="begin">操作</th>
              </tr></thead>
              <tbody><tr v-for="b in r.boxes" :key="b.id">
                <td>{{ b.load_order }}</td>
                <td><DocRef :code="b.id" label="箱号"/><span class="aux">{{ b.sequence_label }}</span></td>
                <td>{{ b.class }}<span class="aux">{{ b.seal }}</span></td>
                <td class="num">{{ qty(b.grams) }}</td><td><StateTag :value="b.load_state" :terms="loadStates"/></td>
                <td v-if="begin" class="stick fit">
                  <button class="btn-link" v-if="b.load_state==='yard'" :disabled="working" @click="postTrip('load',{boxes:[b.id]})">装车</button>
                  <button class="btn-link" v-else @click="box=b.id;action='unload'">卸下</button>
                </td>
              </tr></tbody>
            </table>
          </div>
        </template>
        <template v-else>
          <div class="visit" v-for="s in r.stops" :key="s.id">
            <div class="position">{{ s.position }}</div>
            <div class="stack-tight grow">
              <div class="row-between wrap">
                <div class="row-tight wrap">
                  <strong>{{ s.customer }}</strong><span>{{ s.phone }}</span>
                  <StateTag :value="s.status" :terms="stopStates"/>
                  <span v-if="s.contactless" class="tag orange">无接触</span>
                </div>
                <span class="gloss">{{ s.crates }} 箱　·　{{ qty(s.leg_meters) }} km　·　预计 {{ timeOf(s.planned_in) }} 到达</span>
              </div>
              <span>{{ s.address }}　{{ s.opens }}–{{ s.shuts }}</span>
              <div class="row-between wrap">
                <DocRef :code="s.tracking" label="运单号"/>
                <div class="actions" v-if="travelling&&!['exception','delivered'].includes(s.status)">
                  <button class="btn-link negative" @click="visit(s,'incident')">报异常</button>
                  <button v-if="s.status==='transit'" class="btn btn-small" :disabled="working" @click="arrive(s.id)">登记到达</button>
                  <button class="btn-primary btn-small" @click="visit(s,'sign')">签收</button>
                </div>
                <span v-if="s.received_by">{{ s.received_by }}　{{ stamp(s.completed_at) }} 签收</span>
                <span class="warning" v-if="s.problem">{{ s.problem }}</span>
              </div>
            </div>
          </div>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn-link negative" v-if="begin" @click="action='cancel'">取消车班</button>
      <span class="grow"/>
      <button class="btn" @click="$emit('close')">关闭</button>
      <template v-if="r&&begin">
        <button class="btn-primary" v-if="loaded<r.boxes.length" @click="view='boxes'; action='load'">整车装载</button>
        <button class="btn-primary" v-else @click="depart"><Truck :size="16"/>发车</button>
      </template>
      <button class="btn-primary" v-if="travelling&&done" @click="action='finish';reason=''">登记归队</button>
    </template>
  </Modal>
  <Ask v-if="names[action]" :title="names[action]" :subtitle="id" :submit="names[action]" :operation="settle"
    :memo="['unload','cancel','incident'].includes(action)?'原因':undefined" :danger="action==='cancel'" @close="action=''">
    <p v-if="action==='depart'">{{ r?.driver_name }}　{{ r?.plate }}　装载 {{ loaded }} 箱</p>
    <p v-if="action==='load'">按清单将剩余 {{ (r?.crates||0)-loaded }} 箱登记上车。</p>
    <p v-if="action==='incident'">{{ stop?.customer }}　未签收周转箱随车退回。</p>
  </Ask>
  <Modal v-if="action==='finish'" title="登记归队" :subtitle="id" :pending="working" :error="reason" submit="确认归队"
    @submit="finish" @close="action=''">
    <label class="field">实际里程（km）<input type="number" step="0.001" min="0" placeholder="按线路记录" v-model="meters"></label>
  </Modal>
  <Modal v-if="action==='sign'&&stop" title="办理签收" :subtitle="stop.tracking" submit="确认签收" :disabled="!choice.length"
    :pending="working" :error="reason" @submit="sign" @close="action=''">
    <div class="stack">
      <p>{{ stop.address }}</p>
      <label v-for="b in stationBoxes" :key="b.id" class="row-tight">
        <input type="checkbox" :value="b.id" v-model="choice">
        {{ b.id }}　{{ b.class }}　{{ qty(b.grams) }} kg
      </label>
      <div class="form-grid">
        <label class="field">签收人<input v-model.trim="recipient" required></label>
        <label class="field">代收关系<input v-model.trim="relation"></label>
        <label class="field">商品状况<input v-model.trim="condition"></label>
        <label class="field">代收货款<input type="number" v-model="paid" min="0" :step="amountStep(unit)" placeholder="0"></label>
        <label class="field span-all">放置位置<input v-model.trim="place" :required="!!stop.contactless"></label>
        <label class="field span-all">交付备注<textarea v-model.trim="notes" rows="2"/></label>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.visit { display:flex; gap:15px; border-bottom:1px solid var(--line); padding:4px 0 16px }
.position { width:32px; height:32px; display:grid; place-items:center; border-radius:50%; background:var(--foam); color:var(--port); font-weight:700 }
</style>
