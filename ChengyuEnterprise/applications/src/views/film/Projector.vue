<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowLeft, ArrowRight } from 'lucide-vue-next'
import { current } from '@/core/district'
import { type Projection, type Roll, serial, sizes } from '@/core/film'
import { useRead } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Strip from './Strip.vue'

const props=defineProps<{volume:Roll;serials:number[];scroll?:boolean}>()
const emit=defineEmits<{close:[];show:[number:number]}>()
const start=ref(props.serials[0]||1)
const limit=ref(2)
const url='films/'+props.volume.id+(props.scroll?'/scroll':'/project')
const {data,loading,error,refresh}=useRead<Projection>(url,current(()=>({
  start:start.value, limit:limit.value,serials:props.serials.join(','),
})))
const finish=computed(()=>Math.min(start.value+limit.value-1,props.volume.originals))
function step(offset:number) {
  start.value=Math.max(1,Math.min(start.value+offset*limit.value,props.volume.originals))
}
</script>

<template>
  <Modal :title="scroll?'连续翻阅':'并排放大'" :subtitle="volume.label" size="xl" @close="emit('close')">
    <div class="stack">
      <div class="row-between wrap" v-if="scroll">
        <div class="row-tight wrap">
          <button class="btn" :disabled="start<=1" @click="step(-1)"><ArrowLeft :size="16"/>上组</button>
          <label class="row-tight">从 <input type="number" v-model.number="start" min="1" :max="volume.originals" aria-label="起始卷内编号"></label>
          <span>到 {{finish}} / {{volume.originals}}</span>
          <button class="btn" :disabled="finish>=volume.originals" @click="step(1)">下组<ArrowRight :size="16"/></button>
        </div>
        <select v-model="limit" aria-label="一组张数">
          <option v-for="n of [1,2,3,4,6]" :key="n" :value="n">每组 {{n}} 张</option>
        </select>
      </div>
      <AsyncState :loading="loading" :error="error" :empty="!data?.items.length" label="本卷没有这一组单据" @retry="refresh">
        <div class="projection">
          <div v-for="r in data?.items" :key="r.requested" class="station stack">
            <div class="row-between">
              <button class="stub-number" @click="emit('show',r.requested)">{{serial(r.requested)}} · 原件</button>
              <span class="gloss">第 {{r.leaf}} 页 · {{r.column}} 栏</span>
            </div>
            <Strip :lines="r.text" :caption="r.reference" :subtitle="'起点 '+r.address+'　/　'+sizes(r.length)" :dense="(data?.items.length||0)>1"/>
          </div>
        </div>
      </AsyncState>
    </div>
  </Modal>
</template>
<style scoped>
input { width:100px }
.projection { display:flex; gap:18px; overflow:auto; padding-bottom:6px }
.station { flex:1 0 min(365px,95%); min-width:0 }
.station :deep(.strip) { flex:1 }
</style>
