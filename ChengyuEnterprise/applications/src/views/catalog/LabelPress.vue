<script setup lang="ts">
import { computed,ref } from 'vue'
import { Printer } from 'lucide-vue-next'
import { useAction,notify } from '@/core/notices'
import { doc,post } from '@/core/rpc'
import { currency,shop } from '@/core/station'
import { type PriceLabel,storeQuery } from '@/core/catalog'
import { money } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{records:PriceLabel[]}>()
const emit=defineEmits<{saved:[];close:[]}>()
const {perform,working,reason}=useAction()
const list=ref<HTMLElement>()
const printed=ref(false)
const count=computed(()=>props.records.reduce((s,r)=>s+r.quantity,0))
const mode=ref<'small'|'large'>('large')

function print() {
  const frame=document.createElement('iframe')
  frame.title='价签排版'
  frame.className='print-frame'
  document.body.append(frame)
  const page=frame.contentDocument!
  const style=page.createElement('style')
  const narrow=mode.value==='small'
  style.textContent=[
    '@page {size: A4; margin: 9mm}',
    'body {margin:0;font-family:"Microsoft YaHei",sans-serif;display:flex;flex-wrap:wrap;align-content:start}',
    'article {display:flex;flex-direction:column;justify-content:space-between;border:.2mm dashed #777;break-inside:avoid;box-sizing:border-box;',
    narrow?'width:60mm;height:32mm;padding:2mm':'width:90mm;height:50mm;padding:4mm',
    '} small{font-size:'+(narrow?'8pt':'10pt')+'}',
    'h3 {margin:0;font-size:'+(narrow?'10pt':'14pt')+'}',
    'div {display:flex;align-items:baseline;justify-content:space-between}',
    'b {font-size:'+(narrow?'18pt':'28pt')+'} .copies{display:none}',
  ].join('')
  page.head.append(style)
  const labels=list.value!.querySelectorAll('article')
  for (const [i,record] of props.records.entries()) {
    for (let n=0;n<record.quantity;n++) page.body.append(labels[i].cloneNode(true))
  }
  frame.contentWindow!.onafterprint=()=>frame.remove()
  frame.contentWindow!.print()
  printed.value=true
}
function mark() {
  perform(async()=>{
    for (const label of props.records) await post(doc('labels',label.id,'print'),storeQuery())
    notify('已登记价签打印',count.value+' 张')
    emit('saved')
  },true)
}
</script>

<template>
  <Modal size="lg" title="价签预览" :subtitle="shop.name+' · 共 '+count+' 张'" :pending="working" :error="reason" @close="emit('close')">
    <div class="stack">
      <div class="row-between wrap">
        <div class="segments">
          <button :aria-pressed="mode==='large'" @click="mode='large'">90 × 50 mm</button>
          <button :aria-pressed="mode==='small'" @click="mode='small'">60 × 32 mm</button>
        </div>
        <span class="gloss">打印纸张 A4 · 使用实际尺寸</span>
      </div>
      <div class="labels" ref="list" :class="mode">
        <article v-for="r in records" :key="r.id">
          <small>{{ shop.name }}<span class="copies"> × {{ r.quantity }}</span></small>
          <h3>{{ r.description }}</h3>
          <div><b>{{ money(r.price,currency,true) }}</b><span> / {{ r.unit }}</span></div>
          <small>{{ r.sku }}　{{ r.id }}</small>
        </article>
      </div>
      <p class="gloss">确认出纸后标记完成，可在总部的价签记录重印。</p>
    </div>
    <template #actions>
      <button class="btn" @click="emit('close')">稍后打印</button>
      <button class="btn" @click="print"><Printer :size="16"/>打印</button>
      <button class="btn-primary" :disabled="!printed || working" @click="mark">标记完成</button>
    </template>
  </Modal>
</template>

<style scoped>
.labels { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,285px),1fr)); gap: 15px; background: var(--light); padding: 15px }
.labels.small { grid-template-columns: repeat(auto-fit,minmax(min(100%,215px),1fr)) }
article { display: grid; gap: 7px; padding: 18px; border: 1px dashed #a3b5bf; background: white }
article div, article small { display:flex;align-items:baseline;justify-content:space-between }
article b { color: var(--port); font: var(--strong) 28px var(--font-number) }
article small { color:var(--quiet) }
.small article { padding: 12px }
.small article b { font-size: 22px }
</style>
