<script setup lang="ts">
import { shallowRef,reactive,ref } from 'vue'
import { Archive,Download,FolderOpen } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { storeName,shop } from '@/core/station'
import { useList,useRead } from '@/core/lists'
import { storeQuery,storeForm } from '@/core/catalog'
import { copyOperation,exchangeStates,messageTypes } from '@/core/exchange'
import { useAction,notify } from '@/core/notices'
import { saveBlob } from '@/core/export'
import { stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'

interface Parcel {
  id:string
  seq_from:number
  seq_to:number
  created:string
  submitted?:string
  status:string
  received:number
  note:string
  items:{record:string;position:number;state:string;receipt?:string}[]
}
interface ExportReport {
  filename:string
  number:string
  destination:string
  count:number
  content:string
  sent:string
}
interface Inspection extends ExportReport {
  items:{id:string;kind:string;ref:string;issued:string}[]
}
interface Handover {
  number:string
  store_id:string
  receipts:{record:string;accepted:boolean;ref:string}[]
  date:string
}
const emit=defineEmits<{changed:[]}>()
const parcels=useList<Parcel>('sync/parcels',storeQuery)
const id=ref('')
const {data:manifest,loading,error,refresh}=useRead<Parcel>(()=>doc('sync/parcels',id.value),storeQuery,()=>!!id.value)
const packing=ref(false)
const form=reactive({capacity:200,after:0,all:false,note:''})
const kinds=ref<string[]>([])
const result=shallowRef<ExportReport>()
const content=ref('')
const preview=shallowRef<Inspection>()
const source=ref<HTMLInputElement>()
const acknowledgement=ref<HTMLInputElement>()
const delivery=shallowRef<Handover>()
const {working,reason,perform}=useAction()
function start() {
  result.value=undefined
  form.after=0
  form.all=false
  form.note=''
  kinds.value=[]
  reason.value=''
  packing.value=true
}
function download() {
  const packet=result.value!
  const data=Uint8Array.from(atob(packet.content),ch=>ch.charCodeAt(0))
  saveBlob(packet.filename,new Blob([data],{type:'application/octet-stream'}))
}
function pack() {
  perform(async()=>{
    result.value=await copyOperation<ExportReport>('parcels',{...form,kinds:kinds.value.length?kinds.value:undefined})
    parcels.refresh()
    download()
  },true)
}
function loadFile() {
  const file=source.value?.files?.[0]
  if(!file) return
  source.value!.value=''
  const reader=new FileReader()
  reader.onload=()=>{
    perform(async()=>{
      content.value=String(reader.result).split(',')[1]
      preview.value=await copyOperation<Inspection>('parcels/inspect',{content:content.value})
      delivery.value=undefined
    })
  }
  reader.readAsDataURL(file)
}
function saveReceipt() {
  saveBlob(delivery.value!.number+'.cyack',new Blob([JSON.stringify(delivery.value)],{type:'application/json'}))
}
function accept() {
  perform(async()=>{
    delivery.value=await post<Handover>('office/parcels/receive',{...storeForm(),store_id:preview.value!.destination,content:content.value})
    saveReceipt()
  },true)
}
function complete() {
  const file=acknowledgement.value?.files?.[0]
  if(!file) return
  acknowledgement.value!.value=''
  perform(async()=>{
    const attachment=JSON.parse(await file.text()) as Handover
    const updated=await copyOperation<Parcel>(doc('parcels',attachment.number,'ack'),{receipts:attachment.receipts})
    notify('交接完成',updated.id+'　'+updated.received+' 笔签收')
    parcels.refresh()
    id.value=updated.id
    emit('changed')
  })
}
</script>

<template>
  <div class="tools">
    <button class="btn-primary" @click="start"><Archive :size="16"/>门店封箱</button>
    <button class="btn" :disabled="working" @click="source?.click()"><FolderOpen :size="16"/>总部验收</button>
    <button class="btn" :disabled="working" @click="acknowledgement?.click()">回填签收单</button>
    <input ref="source" hidden type="file" accept=".cyx" aria-label="电子凭证箱" @change="loadFile">
    <input ref="acknowledgement" hidden type="file" accept=".cyack" aria-label="签收单" @change="complete">
  </div>
  <p class="scope-note">离线时由门店导出 .cyx 文件，送总部验收后，将收到的 .cyack 签收单交回原店。</p>
  <RecordSet :source="parcels" v-slot="{items}" label="未办理过离线交接">
    <table class="grid-table">
      <thead><tr><th>周转箱编号</th><th>序号范围</th><th>封箱时间</th><th>状态</th><th>回填时间</th><th>备注</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><DocRef :code="r.id" link @open="id=r.id"/></td>
        <td>{{ r.seq_from }} – {{ r.seq_to }}</td><td>{{ stamp(r.created) }}</td><td><StateTag :value="r.status" :terms="exchangeStates"/></td>
        <td>{{ stamp(r.submitted) }}</td><td>{{ r.note||'—' }}</td><td><button class="btn-link" @click="id=r.id">清单</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="packing" title="门店封箱" :subtitle="shop.name" :submit="result?undefined:'封箱并导出'"
    :pending="working" :error="reason" @close="packing=false" @submit="pack">
    <div class="form-grid" v-if="!result">
      <label class="field">起始序号之后<input type="number" min="0" required v-model.number="form.after"></label>
      <label class="field">单箱最多单据数<input type="number" min="1" required v-model.number="form.capacity"></label>
      <div class="field span-all">单据类型（不选为全部）
        <div class="row-wide wrap">
          <label class="field-inline" v-for="k in ['sale','refund','contact','tender-correction']" :key="k">
            <input type="checkbox" v-model="kinds" :value="k">{{ messageTypes[k] }}
          </label>
        </div>
      </div>
      <label class="field span-all">交接备注<input v-model="form.note"></label>
      <label class="field-inline span-all"><input type="checkbox" v-model="form.all">包含已回传单据</label>
    </div>
    <div class="stack" v-else>
      <h2>{{ result.filename }}</h2>
      <p>共 {{ result.count }} 笔单据。请保留此文件，交由总部接收。</p>
    </div>
    <template #actions><button class="btn" @click="download"><Download :size="16"/>再次下载</button><button class="btn-primary" @click="packing=false">完成</button></template>
  </Modal>
  <Modal v-if="preview" title="总部验收" :subtitle="preview.number" size="lg" :error="reason" :pending="working"
    :submit="delivery?undefined:'签收并生成回单'" @submit="accept" @close="preview=undefined">
    <div class="stack">
      <div class="row-between wrap">
        <strong>{{ storeName(preview.destination) }}</strong><span>{{ stamp(preview.sent) }}</span><span>{{ preview.count }} 笔</span>
      </div>
      <p v-if="delivery" class="success">已签收 {{ delivery.receipts.length }} 笔，请将回单送回门店。</p>
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>门店发送编号</th><th>类型</th><th>原始单据</th><th>登记时间</th></tr></thead>
          <tbody><tr v-for="r in preview.items" :key="r.id">
            <td class="mono">{{ r.id }}</td><td>{{ messageTypes[r.kind]||r.kind }}</td><td class="mono">{{ r.ref }}</td><td>{{ stamp(r.issued) }}</td>
          </tr></tbody>
        </table>
      </div>
    </div>
    <template #actions><button class="btn" @click="saveReceipt">下载签收单</button><button class="btn-primary" @click="preview=undefined">完成</button></template>
  </Modal>
  <Modal v-if="id" title="周转箱清单" :subtitle="id" @close="id=''">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack" v-if="manifest">
        <div class="row-between">已签收 {{ manifest.received }} / {{ manifest.items.length }} 笔<StateTag :value="manifest.status" :terms="exchangeStates"/></div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>序号</th><th>门店发送编号</th><th>状态</th><th>回执</th></tr></thead>
            <tbody><tr v-for="r in manifest.items" :key="r.record">
              <td>{{ r.position }}</td><td class="mono">{{ r.record }}</td><td><StateTag :value="r.state" :terms="exchangeStates"/></td>
              <td class="mono">{{ r.receipt||'—' }}</td>
            </tr></tbody>
          </table>
        </div>
      </div>
    </AsyncState>
  </Modal>
</template>
