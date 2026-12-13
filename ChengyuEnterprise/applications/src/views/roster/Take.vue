<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { issue } from '@/core/district'
import { upload } from '@/core/concourse'
import { useAction, notify } from '@/core/notices'
import { modes, type Bundle, type Reader } from '@/core/roster'
import Modal from '@/shared/Modal.vue'
import Entries from './Entries.vue'

const props=defineProps<{machines:Reader[];code:string}>()
const emit=defineEmits<{close:[];save:[string]}>()
const {working,reason,perform}=useAction()
const origin=ref('cartridge')
const code=ref(props.code||props.machines[0].code)
const selected=ref(props.code?[props.code]:props.machines.filter(r=>r.enabled).map(r=>r.code))
const all=ref(false)
const detailed=ref(false)
const from=ref('')
const until=ref('')
const subject=ref('')
const file=shallowRef<File>()
const preview=shallowRef<Bundle>()
const disabled=computed(()=>preview.value?!preview.value.consoles:origin.value==='file'?!file.value:!selected.value.length)
function pick(e:Event){
  file.value=(e.target as HTMLInputElement).files?.[0]
}
function run(){
  perform(async()=>{
    const values=origin.value==='file'?{
      code:code.value,name:file.value!.name,content:await upload(file.value!),
    }:{
      readers:selected.value,origin:origin.value,all:all.value,from:from.value,to:until.value,
      detailed:origin.value==='serial'&&detailed.value,
    }
    const path='roster/collections'
    const spec={...values,subject:subject.value}
    if(!preview.value){
      preview.value=await issue<Bundle>(path+'/preview',spec)
      return
    }
    const doc=await issue<Bundle>(path,spec)
    notify('已抄收 '+doc.total+' 笔',doc.id)
    emit('save',doc.id)
  },true)
}
</script>

<template>
  <Modal :title="preview?'核对原带':'交接收带'" :size="preview?'xl':'lg'"
    :submit="preview?'抄收登记':'试读原带'" :pending="working" :error="reason" :disabled="disabled"
    @close="emit('close')" @submit="run">
    <div class="stack">
      <template v-if="!preview">
        <nav class="tabs">
          <button v-for="(title,k) in modes" :key="k" type="button" :aria-pressed="origin===k" @click="origin=k">
            {{title}}
          </button>
        </nav>
        <div class="form-grid" v-if="origin==='file'">
          <label class="field"><span>对应卡钟</span>
            <select v-model="code">
              <option v-for="r in machines" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}</option>
            </select>
          </label>
          <label class="field"><span>交接盘文件</span><input type="file" accept=".kq" @change="pick"></label>
        </div>
        <template v-else>
          <div class="form-grid">
            <label v-for="r in machines" :key="r.code" class="field-inline">
              <input type="checkbox" v-model="selected" :value="r.code">{{r.code}} · {{r.name}}
              <span class="subtle">待抄 {{r.pending}} 笔</span>
            </label>
          </div>
          <div class="form-grid">
            <label class="field"><span>机上日期自</span><input type="date" v-model="from"></label>
            <label class="field"><span>至</span><input type="date" v-model="until"></label>
            <label class="field-inline"><input type="checkbox" v-model="all">包括已抄原带</label>
            <label v-if="origin==='serial'" class="field-inline"><input type="checkbox" v-model="detailed">出逐页清册</label>
          </div>
        </template>
      </template>
      <template v-else>
        <p>{{preview.consoles}} 台设备　原带 {{preview.presented}} 笔　实收 {{preview.total}} 笔
          　待查 {{preview.unassigned}} 笔　已有 {{preview.repeats}} 笔</p>
        <Entries v-if="preview.total" :items="preview.items"/>
        <p class="subtle" v-else>未读到待抄的原带记录。</p>
      </template>
      <label class="field"><span>交接主题</span><input v-model.trim="subject" placeholder="默认使用营业日"></label>
    </div>
    <template #leading>
      <button type="button" class="btn" v-if="preview" @click="preview=undefined">重选</button>
    </template>
  </Modal>
</template>
