<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { Download } from 'lucide-vue-next'
import { deliver, issue } from '@/core/district'
import { upload } from '@/core/concourse'
import { useAction, notify } from '@/core/notices'
import { today } from '@/core/station'
import type { Order, Paper, Preview } from '@/core/rail'
import Modal from '@/shared/Modal.vue'
import Proofs from './Proofs.vue'

const props=defineProps<{panel:string}>()
const emit=defineEmits<{close:[];save:[string]}>()
const {reason,working,perform}=useAction()
const source=ref('sgd')
const spec=ref('gb18030')
const day=ref(today.value)
const name=ref('')
const text=ref('')
const file=shallowRef<File>()
const packet=ref('')
const filename=ref('')
const paper=shallowRef<Paper>()
const doc=shallowRef<Preview>()
const disabled=computed(()=>doc.value?!doc.value.pieces:source.value==='paste'?!text.value.trim():!file.value)
function clear(id:string) {
  source.value=id
  file.value=undefined
  reason.value=''
  doc.value=undefined
  paper.value=undefined
}
function select(event:Event){
  const input=event.target as HTMLInputElement
  file.value=input.files?.[0]
}
function payload(){
  return {panel:props.panel,day:day.value,content:packet.value,name:filename.value,title:name.value}
}
function submit(){
  perform(async()=>{
    if(doc.value){
      const order=await issue<Order>('rail/import',payload())
      notify('已收机读卡',order.id+' · '+order.pieces+' 张')
      emit('save',order.id)
      return
    }
    if(source.value==='sgd'){
      filename.value=file.value!.name
      packet.value=await upload(file.value!)
      doc.value=await issue<Preview>('rail/import/preview',payload())
      return
    }
    const result=await issue<Paper>('rail/punch',{
      panel:props.panel,day:day.value,name:file.value?.name.replace(/\.csv$/i,'')||name.value||'海鸥制卡',
      encoding:spec.value,content:source.value==='csv'?await upload(file.value!):undefined,
      text:source.value==='paste'?text.value:undefined,
    })
    paper.value=result
    packet.value=result.content
    filename.value=result.name
    doc.value=result.check
  },true)
}
</script>

<template>
  <Modal title="制卡室" :subtitle="panel+' · 海鸥 SG'" :size="doc?'xl':'lg'"
    :submit="doc?'收卡送审':source==='sgd'?'读卡核对':'制卡核对'" :disabled="disabled"
    :pending="working" :error="reason" @close="emit('close')" @submit="submit">
    <div class="stack">
      <template v-if="!doc">
        <nav class="tabs">
          <button v-for="(label,k) in {sgd:'读机读卡',csv:'交换表制卡',paste:'粘贴表格'}" :key="k" type="button"
            :aria-pressed="source===k" @click="clear(k)">{{label}}</button>
        </nav>
        <div class="form-grid">
          <label class="field"><span>营业日</span><input type="date" required v-model="day"></label>
          <label class="field" v-if="source!=='sgd'"><span>表格编码</span>
            <select v-model="spec"><option value="gb18030">GB18030</option><option value="utf-8">UTF-8</option></select>
          </label>
          <label v-if="source==='paste'" class="field span-all"><span>逗号分列，首行写字段名</span>
            <textarea v-model="text" rows="6" required
              placeholder="签位,货号,印字,型号,单位,币种,正常价,附注&#10;031-01,P000003,洛川苹果,paper,500克,CNY,15.80,散称"/>
          </label>
          <label v-else class="field span-all"><span>{{source==='sgd'?'机读卡（.sgd）':'交换表（.csv）'}}</span>
            <input :key="source" type="file" :accept="source==='sgd'?'.sgd':'.csv'" @change="select">
          </label>
        </div>
        <p class="subtle">签位与控制盒对应。外店交来的卡，请核实本店货号、币种和营业日。</p>
      </template>
      <template v-else>
        <p>{{filename}}　<span class="subtle" v-if="paper">{{paper.bytes}} 字节 · {{paper.pages}} 页领签单</span></p>
        <Proofs :doc="doc"/>
      </template>
      <label class="field"><span>换签主题</span><input v-model.trim="name"></label>
    </div>
    <template #leading>
      <button v-if="doc" type="button" class="btn" @click="clear(source)">重新选取</button>
      <button v-if="paper" type="button" class="btn-link" @click="deliver(paper)"><Download :size="15"/>另存机读卡</button>
    </template>
  </Modal>
</template>
