<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { current, deliver, issue, type PackageFile } from '@/core/district'
import { operator } from '@/core/station'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { money, numeric } from '@/core/format'
import { sizes, type Film } from '@/core/film'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

interface Preview {
  pages:number
  encoding:string
  bytes:number
  items:string[]
  layout:{width:number;height:number}
  summary:{amount:number;count:number;pages:number}
}
const props=defineProps<{volume:Film;serials:number[]}>()
const emit=defineEmits<{close:[];done:[]}>()
const url='films/'+props.volume.id+'/press'
const form=ref(props.serials.length?'slips':'index')
const machine=ref(props.volume.template==='east'?'DC-104':'DP-132')
const order=ref('')
const separate=ref(false)
const page=ref(1)
const printers=useRead<{models:Record<string,string>;forms:Record<string,string>}>('film-press',current())
const options=computed(()=>({
  form:form.value,printer:machine.value,order:order.value,serials:props.serials.join(','),
  one_each:form.value==='slips'&&separate.value?1:undefined,
}))
watch(options,()=>{page.value=1})
const {data,loading,error,refresh}=useRead<Preview>(url,current(()=>({...options.value,operator:operator.value,page:page.value})))
const {reason,working,perform}=useAction()
function print() {
  perform(async()=>{
    const file=await issue<PackageFile>(url,options.value)
    deliver(file)
    notify('连续纸已排好',file.name)
    emit('done')
  },true)
}
</script>

<template>
  <Modal size="xl" title="复印室" :subtitle="volume.label" submit="导出连续纸" @submit="print"
    :error="reason" :pending="working" :disabled="!data?.pages||loading" @close="emit('close')">
    <div class="stack">
      <div class="row-tight wrap">
        <select v-model="machine" aria-label="打印设备">
          <option v-for="(title,id) in printers.data.value?.models" :key="id" :value="id">{{title}}</option>
        </select>
        <select v-model="form" aria-label="复印格式">
          <option v-for="(title,id) in printers.data.value?.forms" :key="id" :value="id">{{title}}</option>
        </select>
        <select v-model="order" aria-label="排印顺序">
          <option value="">卷内次序</option><option value="pair">按参照号</option>
          <option value="paper">发生时刻</option><option value="operator">按来源</option>
        </select>
        <label class="row-tight" v-if="form==='slips'"><input type="checkbox" v-model="separate">每单另起一张</label>
      </div>
      <AsyncState :loading="loading" :error="error||printers.error.value" :empty="!data?.pages" label="没有可供排印的原件" @retry="refresh">
        <template v-if="data">
          <div class="row-between wrap">
            <span>已排 {{numeric(data.summary.count)}} 件　·　{{data.summary.pages}} 页底片　·　营业额 {{money(data.summary.amount,volume.currency,true)}}</span>
            <small class="gloss">{{data.encoding.toUpperCase()}}　·　{{sizes(data.bytes)}}</small>
          </div>
          <div class="printer">
            <pre>{{data.items.join('\n').trimEnd()}}</pre>
          </div>
          <div class="row-between wrap">
            <span class="gloss">{{data.layout.width}} 列 × {{data.layout.height}} 行</span>
            <div class="row-tight">
              <button type="button" class="btn-icon" aria-label="前张" :disabled="page<=1" @click="page--"><ChevronLeft :size="16"/></button>
              <input type="number" aria-label="纸张序号" min="1" :max="data.pages" v-model.lazy.number="page">
              <span>/ {{numeric(data.pages)}} 张</span>
              <button type="button" class="btn-icon" aria-label="后张" :disabled="page>=data.pages" @click="page++"><ChevronRight :size="16"/></button>
            </div>
          </div>
        </template>
      </AsyncState>
    </div>
  </Modal>
</template>
<style scoped>
input[type=number] { width:90px }
.printer { background:#dfe7e6; padding:18px; max-height:52vh; overflow:auto }
pre {
  margin:auto; width:max-content; min-height:28vh; white-space:pre; border-inline:1px dashed #a6b9b5;
  color:#263738; padding:0 10px 16px; font:12px/1.55 Consolas,"NSimSun",monospace;
  background:repeating-linear-gradient(180deg,#fffef9,#fffef9 3.1em,#edf6e9 3.1em,#edf6e9 6.2em);
  box-shadow:0 1px 4px #16383924
}
</style>
