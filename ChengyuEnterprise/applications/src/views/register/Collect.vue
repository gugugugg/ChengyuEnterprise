<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Download, FileInput, FolderOpen } from 'lucide-vue-next'
import { current, deliver, issue } from '@/core/district'
import { upload } from '@/core/concourse'
import { subjects, columns, type Book, type Format, type Preview, type Sheet, type Exported } from '@/core/register'
import { shop, storeShort, today } from '@/core/station'
import { numeric } from '@/core/format'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import SlipData from '@/shared/SlipData.vue'
import Selection from './Selection.vue'

const props=defineProps<{initial:string}>()
const emit=defineEmits<{close:[];done:[row:Book]}>()
const family=ref(props.initial||'item')
const source=ref('')
const external=ref(false)
const title=ref('')
const period=ref(today.value)
const rows=ref(500)
const label=ref('')
const notes=ref('')
const criteria=ref<Sheet>({})
const profile=ref('')
const selected=ref<File>()
const preview=ref<Preview>()
const encoded=ref('')
const page=ref(0)
const {working,reason,perform}=useAction()
const {data:formats,error}=useRead<Format[]>('register/formats',current())
const choices=computed(()=>formats.value?.filter(f=>f.family===family.value)||[])
const format=computed(()=>choices.value.find(f=>f.profile===profile.value))
const sample=computed(()=>preview.value?.items[page.value])
const heading=computed(()=>storeShort(shop.value)+' · '+subjects[family.value]+'移交 '+period.value)
watch(choices,list=>{profile.value=list[0]?.profile||''})
watch([profile,external],()=>{
  selected.value=undefined
  preview.value=undefined
  source.value=profile.value
  encoded.value=''
  reason.value=''
})
function inspect(event:Event) {
  const file=(event.target as HTMLInputElement).files?.[0]
  selected.value=file
  preview.value=undefined
  if(!file)return
  perform(async()=>{
    encoded.value=await upload(file)
    const data=await issue<Preview>('register/formats/'+profile.value+'/inspect',{data:encoded.value})
    preview.value=data
    page.value=0
  },true)
}
function download() {
  perform(async()=>{
    const data=await issue<Exported>('register/formats/'+profile.value+'/export',{
      as_of:period.value,criteria:criteria.value,
    })
    const extension=format.value?.separator==='tab'?'tsv':'csv'
    const name=[storeShort(shop.value),format.value?.name,period.value].join('-')+'.'+extension
    deliver({content:data.data,mime:'application/octet-stream',name})
    notify('已导出 '+numeric(data.count)+' 行',data.encoding+' · '+name)
  },true)
}
function collect() {
  perform(async()=>{
    const info=external.value?{
      profile:profile.value,source:source.value,data:encoded.value,file_name:selected.value?.name,
    }:{criteria:criteria.value}
    const data=await issue<Book>('register/booklets',{
      ...info,family:family.value,as_of:period.value,part_rows:rows.value,title:title.value||heading.value,
      label:label.value,notes:notes.value,
    })
    notify('已登记 '+numeric(data.expected)+' 行',data.title)
    emit('done',data)
  },true)
}
</script>

<template>
  <Modal title="新建交接簿" :subtitle="shop.name" size="xl" submit="登记交接簿" :pending="working"
      :error="reason||error" :disabled="external&&!preview?.count" @close="emit('close')" @submit="collect">
    <div class="split-fields">
      <div class="stack">
        <nav class="tabs">
          <button type="button" :aria-pressed="!external" @click="external=false"><FolderOpen :size="16"/>连锁主档</button>
          <button type="button" :aria-pressed="external" @click="external=true"><FileInput :size="16"/>分店移交表</button>
        </nav>
        <label class="field"><span>簿册题名</span><input v-model.trim="title" :placeholder="heading"></label>
        <div class="form-grid">
          <label class="field"><span>资料类别</span><select v-model="family" :disabled="working">
            <option v-for="(name,key) in subjects" :key="key" :value="key">{{name}}</option>
          </select></label>
          <label class="field"><span>资料日期</span><input v-model="period" type="date" required></label>
          <label class="field"><span>每卷行数</span><input v-model.number="rows" type="number" min="1" required></label>
          <label class="field"><span>场次或批号</span><input v-model.trim="label"></label>
        </div>
        <label class="field"><span>交接说明</span><textarea rows="2" v-model.trim="notes"></textarea></label>
        <div class="form-grid">
          <label class="field"><span>{{external?'来表格式':'副本格式'}}</span>
            <select v-model="profile" :disabled="working">
              <option v-for="f in choices" :key="f.profile" :value="f.profile">{{f.name}}</option>
            </select>
          </label>
          <label v-if="external" class="field"><span>来源代号</span><input v-model.trim="source" required></label>
          <button v-else type="button" class="btn copy-file" :disabled="!format||working" @click="download">
            <Download :size="16"/>导出移交表
          </button>
        </div>
        <p v-if="format" class="gloss">{{format.encoding}}　·　{{format.separator==='tab'?'制表符':'逗号'}}分列<br>
          {{format.columns.map(pair=>pair[0]).join('　')}}
        </p>
      </div>
      <div v-if="external" class="stack">
        <label class="field"><span>移交文件</span><input type="file" :key="profile" @change="inspect" :disabled="working" required></label>
        <p class="gloss" v-if="!preview">选择文件后，核对源字段与转换后的资料。文件编码和列名按左侧表式办理。</p>
        <template v-if="preview">
          <div class="row-between wrap">
            <h3>共 {{numeric(preview.count)}} 行</h3>
            <div class="actions">
              <button type="button" class="btn" :disabled="page===0" @click="page--">上一行</button>
              <span>{{page+1}} / {{preview.items.length}}</span>
              <button type="button" class="btn" :disabled="page>=preview.items.length-1" @click="page++">下一行</button>
            </div>
          </div>
          <template v-if="sample">
            <details class="record"><summary>第 {{sample.line}} 行原文</summary><SlipData :data="sample.source"/></details>
            <h3>拟交资料</h3>
            <SlipData :data="sample.record" :fields="columns"/>
          </template>
        </template>
      </div>
      <div v-else class="stack">
        <div><h3>抽取条件</h3><p class="subtle">同一簿册按原编号顺序编卷。</p></div>
        <Selection :family="family" v-model="criteria"/>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.copy-file{align-self:end}
</style>
