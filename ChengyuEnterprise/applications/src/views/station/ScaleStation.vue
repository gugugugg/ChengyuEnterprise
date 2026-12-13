<script setup lang="ts">
import { reactive,ref } from 'vue'
import { Plus, RefreshCw, Scale, ScanLine } from 'lucide-vue-next'
import { currency } from '@/core/station'
import { storeQuery,storeForm,type Product } from '@/core/catalog'
import { money,stamp,numeric } from '@/core/format'
import { post } from '@/core/rpc'
import { useList } from '@/core/lists'
import { type Device,type ScalePreset,type Weight,scaleCodes } from '@/core/equipment'
import { notify,useAction } from '@/core/notices'
import { printSheets } from '@/core/paper'
import RecordSet from '@/shared/RecordSet.vue'
import DevicePrint from '@/shared/DevicePrint.vue'
import ProductLookup from '@/shared/ProductLookup.vue'
import Modal from '@/shared/Modal.vue'
import WeighDialog from './WeighDialog.vue'

interface Reading {
  id:string
  expected_grams:number
  indicated_grams:number
  actual_grams:number
  tolerance:number
  passed:number
  operator:string
  created_at:string
}
const props=defineProps<{unit:Device}>()
const emit=defineEmits<{changed:[]}>()
const tab=ref('slips')
const day=ref('')
const barcode=ref('')
const mode=ref('')
const slips=useList<Weight>('devices/scale/slips',()=>({
  ...storeQuery(),date:day.value,barcode:barcode.value.trim(),mode:mode.value,
}),{enabled:()=>tab.value==='slips'})
const presets=useList<ScalePreset>('devices/scale/keys',storeQuery,{enabled:()=>tab.value==='keys'})
const inspections=useList<Reading>('devices/scale/inspections',storeQuery,{enabled:()=>tab.value==='checks'})
const weighing=ref(false)
const current=ref<ScalePreset>()
const assigning=ref(false)
const editing=ref<ScalePreset>()
const product=ref<Product>()
const key=reactive({plu:0,tare_grams:0,pack_until:0,pack_label:'散称',mode:'gross'})
const inspecting=ref(false)
const check=reactive({
  expected_grams:1000,indicated_grams:1000,tolerance:Number(props.unit.profile.rounding),
})
const {working,reason,perform}=useAction()
function start(p?:ScalePreset) {
  current.value=p
  weighing.value=true
}
function changed() {
  emit('changed')
  if(tab.value==='slips') slips.refresh()
}
function edit(p?:ScalePreset) {
  editing.value=p
  product.value=undefined
  key.plu=p?.plu||0
  key.tare_grams=p?.tare_grams??Number(props.unit.profile.tare_grams)
  key.pack_label=p?.pack_label||'散称'
  key.mode=p?.mode||String(props.unit.profile.mode)
  key.pack_until=p?.pack_until||0
  reason.value=''
  assigning.value=true
}
function suggest(p:Product) {
  key.plu=Number(p.sku.slice(1))||0
  key.pack_until=p.shelf_days||0
}
function assign() {
  perform(async()=>{
    const row=await post<ScalePreset>('devices/scale/settings',{
      ...storeForm(),sku:editing.value?.sku||product.value!.sku,...key,
    })
    notify('快捷键已下发','PLU '+row.plu+' · '+row.name)
    assigning.value=false
    presets.refresh()
    emit('changed')
  },true)
}
function inspect() {
  perform(async()=>{
    const row=await post<Reading>('devices/scale/inspect',{...storeForm(),...check})
    notify(row.passed?'校验合格':'示值偏差超出容许值',row.id,row.passed?'good':'error')
    inspecting.value=false
    inspections.refresh()
    emit('changed')
  },true)
}
function update() {
  perform(async()=>{
    const result=await post<{published:number;total:number}>('devices/scale/refresh',storeForm())
    notify('秤价已同步','共 '+result.total+' 项，已更新 '+result.published+' 项')
    presets.refresh()
    emit('changed')
  })
}
function print(r:Weight) {
  printSheets({title:r.name,compact:true,meta:[r.barcode],receipt:r.qty_milli+' g　'+money(r.amount,currency.value,true)})
}
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="tab==='slips'" @click="tab='slips'">称重标签</button>
      <button :aria-pressed="tab==='keys'" @click="tab='keys'">秤上快捷键</button>
      <button :aria-pressed="tab==='checks'" @click="tab='checks'">校验记录</button>
    </div>
    <template v-if="tab==='slips'">
      <input type="date" v-model="day" aria-label="称重日期">
      <input type="search" v-model="barcode" placeholder="标签条码">
      <select aria-label="条码模式" v-model="mode">
        <option value="">全部模式</option><option v-for="(v,k) in scaleCodes" :key="k" :value="k">{{ v }}</option>
      </select>
    </template>
    <span class="grow"/>
    <template v-if="tab==='keys'">
      <button class="btn" @click="update" :disabled="working"><RefreshCw :size="15"/>同步秤价</button>
      <button class="btn-primary" @click="edit()"><Plus :size="16"/>登记快捷键</button>
    </template>
    <button v-else-if="tab==='checks'" class="btn-primary" @click="reason='';inspecting=true"><ScanLine :size="16"/>校验示值</button>
    <button v-else class="btn-primary" @click="start()"><Scale :size="16"/>称重</button>
  </div>
  <RecordSet v-if="tab==='slips'" :source="slips" v-slot="{items}">
    <table class="grid-table">
      <thead><tr><th>秤签 / 时间</th><th>商品</th><th>模式</th><th class="num">毛重 g</th><th class="num">皮重 g</th><th class="num">净重 g</th><th class="num">金额</th><th>关联小票</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><span class="mono">{{ r.barcode }}</span><span class="aux">{{ stamp(r.created_at) }}</span></td>
        <td>{{ r.name }}<span class="aux">PLU {{ r.plu }}</span></td><td>{{ scaleCodes[r.mode] }}</td>
        <td class="num">{{ numeric(r.gross_grams) }}</td><td class="num">{{ numeric(r.tare_grams) }}</td>
        <td class="num weight">{{ numeric(r.qty_milli) }}</td><td class="num">{{ money(r.amount,currency) }}</td>
        <td class="mono">{{ r.ticket||'—' }}</td><td><DevicePrint :id="r.id" template="scale" @paper="print(r)" @done="emit('changed')"/></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else-if="tab==='keys'" :source="presets" v-slot="{items}" label="尚未登记快捷键" hint="未登记商品可按门店货号称重">
    <table class="grid-table">
      <thead><tr><th>PLU</th><th>商品</th><th>包装</th><th class="num">皮重 g</th><th class="num">秤上单价</th><th>模式</th><th>更新</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.plu">
        <td class="mono">{{ r.plu }}</td><td>{{ r.name }}<span class="aux">{{ r.sku }}</span></td>
        <td>{{ r.pack_label }}<span class="aux" v-if="r.pack_until">{{ r.pack_until }} 天</span></td><td class="num">{{ r.tare_grams }}</td>
        <td class="num">{{ money(r.price,currency) }} / {{ r.unit }}</td><td>{{ scaleCodes[r.mode] }}</td>
        <td class="timestamp">{{ stamp(r.changed_at) }}</td>
        <td><div class="row-buttons"><button class="btn-link" @click="edit(r)">调整</button><button class="btn-link" @click="start(r)">称重</button></div></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else :source="inspections" v-slot="{items}">
    <table class="grid-table">
      <thead><tr><th>时间</th><th>校验人</th><th class="num">标重 g</th><th class="num">示值 g</th><th class="num">修正值 g</th><th class="num">允差 g</th><th>结论</th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td>{{ stamp(r.created_at) }}</td><td>{{ r.operator }}</td><td class="num">{{ r.expected_grams }}</td>
        <td class="num">{{ r.indicated_grams }}</td><td class="num">{{ r.actual_grams }}</td><td class="num">±{{ r.tolerance }}</td>
        <td><span :class="r.passed?'tag green':'tag red'">{{ r.passed?'合格':'超差' }}</span></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <WeighDialog v-if="weighing" :preset="current" @changed="changed" @close="weighing=false"/>
  <Modal v-if="assigning" title="秤上快捷键" :subtitle="editing?.name" submit="下发到计价秤"
    :pending="working" :error="reason" :disabled="!editing&&!product" @close="assigning=false" @submit="assign">
    <div class="form-grid">
      <div v-if="!editing" class="field span-all">称重商品<ProductLookup v-model="product" weighted autofocus @select="suggest"/></div>
      <label class="field">快捷键 PLU<input type="number" min="1" v-model.number="key.plu" :readonly="!!editing" required></label>
      <label class="field">皮重（克）<input type="number" min="0" v-model.number="key.tare_grams" required></label>
      <label class="field">包装名称<input v-model.trim="key.pack_label" required></label>
      <label class="field">保质天数<input type="number" min="0" v-model.number="key.pack_until"></label>
      <label class="field span-all">标签制式<select v-model="key.mode">
        <option v-for="(v,k) in scaleCodes" :key="k" :value="k">{{ v }}</option>
      </select></label>
      <p class="subtle span-all">若快捷键已有绑定，保存后将改用本次登记的商品及门店售价。</p>
    </div>
  </Modal>
  <Modal v-if="inspecting" title="校验示值" size="sm" submit="记录校验" :pending="working" :error="reason" @close="inspecting=false" @submit="inspect">
    <div class="stack">
      <label class="field">砝码标准重量（克）<input type="number" min="1" v-model.number="check.expected_grams" required></label>
      <label class="field">现场读数（克）<input type="number" min="1" v-model.number="check.indicated_grams" required></label>
      <label class="field">容许偏差（克）<input type="number" min="0" v-model.number="check.tolerance" required></label>
    </div>
  </Modal>
</template>
