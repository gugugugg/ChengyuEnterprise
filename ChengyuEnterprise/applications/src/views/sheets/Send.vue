<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { current,issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { today, shop, storeShort } from '@/core/station'
import { cycles,week } from '@/core/work'
import { formats,address,type Folder,type Format,type Index,type Draft,
  type Recipient,type Definition,type Values } from '@/core/workbooks'
import Modal from '@/shared/Modal.vue'
import Addresses from './Addresses.vue'
import PeriodFields from './PeriodFields.vue'

const props=defineProps<{scheduled:boolean;publication?:string;groups:Folder[];group?:string}>()
const emit=defineEmits<{close:[];issued:[id:string]}>()
const {data:index}=useRead<Index>('forms',current())
const {data:layouts}=useRead<{items:Definition[]}>('forms/definitions',current({state:'published',limit:100}))
const {data:books}=useRead<{items:Draft[]}>('forms/issues',current({state:'approved',limit:100}),()=>!props.scheduled)
const {working,perform,reason}=useAction()
const mode=ref(props.publication?'issue':'template')
const publication=ref(props.publication||'')
const template=ref('manager')
const definition=ref('')
const format=ref<Format>('xlsx')
const title=ref('')
const memo=ref('')
const values=ref<Values>({range:props.scheduled?'yesterday':'month'})
const group=ref(props.group||'')
const recipientList=ref<Recipient[]>(props.group?[]:[{recipient:'',desk:''}])
const limit=ref<number>()
const first=ref(today.value)
const time=ref('08:00')
const repeat=ref('day')
const weekdays=ref<number[]>([])
const missed=ref('all')
const activeGroup=computed(()=>props.groups.find(r=>r.id===group.value))
const names=computed(()=>activeGroup.value?.recipients.map(address).join('、'))
const selected=computed(()=>{
  if(mode.value==='issue')return books.value?.items.find(r=>r.id===publication.value)
  if(mode.value==='definition')return layouts.value?.items.find(r=>r.ref===definition.value)
  return index.value?.templates.find(r=>r.id===template.value)
})
watch(group,key=>{
  if(key)recipientList.value=recipientList.value.filter(r=>r.recipient)
  else if(!recipientList.value.length)recipientList.value=[{recipient:'',desk:''}]
})
function create(){
  perform(async()=>{
    const params={
      issue:mode.value==='issue'?publication.value:undefined,
      template:mode.value==='template'?template.value:undefined,
      definition:mode.value==='definition'?definition.value:undefined,
      subject:title.value||selected.value?.title,format:format.value,
      group:group.value||undefined,recipients:recipientList.value,memo:memo.value,
      reply_hours:limit.value||undefined,values:values.value,
      calendar:props.scheduled?{
        begin_date:first.value,first_at:time.value,repeat_mode:repeat.value,
        weekdays:repeat.value==='week'?weekdays.value:[],catch_up:missed.value,
      }:undefined,
    }
    const r=await issue<{id:string}>(props.scheduled?'forms/subscriptions':'forms/send',params)
    notify(props.scheduled?'订阅已登记':'已交后台编送',r.id)
    emit('issued',r.id)
  },true)
}
</script>

<template>
  <Modal size="lg" :title="scheduled?'订阅周期报表':'报送文件'" :subtitle="storeShort(shop)+'　·　'+shop.zone"
    :submit="scheduled?'登记订阅':'发送'" :pending="working" :error="reason" @close="emit('close')" @submit="create">
    <div class="stack">
      <div class="form-grid">
        <label class="field"><span>报送类型</span><select v-model="mode">
          <option v-if="!scheduled" value="issue">已签发的定稿</option>
          <option value="template">通用表式取数</option>
          <option value="definition">登记表式取数</option>
        </select></label>
        <label v-if="mode==='issue'" class="field"><span>定稿单</span>
          <input list="approved-forms" v-model.trim="publication" required placeholder="单号">
          <datalist id="approved-forms">
            <option v-for="r in books?.items" :key="r.id" :value="r.id">{{r.title}} · {{r.period_from}}</option>
          </datalist>
        </label>
        <label v-else-if="mode==='definition'" class="field"><span>已发布表式</span>
          <select v-model="definition" required>
            <option value="">请选择表式</option>
            <option v-for="r in layouts?.items" :key="r.ref" :value="r.ref">{{r.title}} · 第 {{r.revision}} 版</option>
          </select>
        </label>
        <label v-else class="field"><span>通用表式</span>
          <select v-model="template" required>
            <option v-for="r in index?.templates" :key="r.id" :value="r.id">{{r.title}}</option>
          </select>
        </label>
      </div>
      <div v-if="mode!=='issue'" class="actions">
        <PeriodFields v-model="values" :periodic="scheduled" :planning="mode==='definition'||template==='plan'"/>
      </div>
      <div class="form-grid three">
        <label class="field"><span>文件主题</span><input v-model.trim="title" :placeholder="selected?.title||'沿用原标题'"></label>
        <label class="field"><span>附件格式</span><select v-model="format">
          <option v-for="(name,k) in formats" :key="k" :value="k">{{name}}</option>
        </select></label>
        <label class="field"><span>签回时限（小时）</span><input v-model.number="limit" type="number" step="any" placeholder="不限定"></label>
      </div>
      <template v-if="scheduled">
        <div class="form-grid three">
          <label class="field"><span>首个执行日</span><input type="date" required v-model="first"></label>
          <label class="field"><span>送达时间</span><input type="time" required v-model="time"></label>
          <label class="field"><span>执行周期</span><select v-model="repeat">
            <option v-for="k in ['day','business','week','month']" :key="k" :value="k">{{cycles[k]}}</option>
          </select></label>
        </div>
        <div class="actions" v-if="repeat==='week'">每周
          <label class="row-tight" v-for="(name,i) in week" :key="name">
            <input type="checkbox" v-model="weekdays" :value="i+1">{{name}}
          </label>
        </div>
        <label class="field-inline">恢复营业后补发
          <select v-model="missed"><option value="all">逐期补发</option>
            <option value="latest">最近一期</option><option value="today">仅当日</option>
          </select>
        </label>
      </template>
      <label v-else class="field"><span>派工附言</span><input v-model.trim="memo"></label>
      <label class="field"><span>收件组</span><select v-model="group">
        <option value="">按人指定</option>
        <option v-for="r in groups.filter(g=>g.active)" :key="r.id" :value="r.id">{{r.name}} · {{r.size}} 人</option>
      </select><small v-if="names">{{names}}</small></label>
      <Addresses v-model="recipientList"/>
    </div>
  </Modal>
</template>
