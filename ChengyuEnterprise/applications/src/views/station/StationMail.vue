<script setup lang="ts">
import { ref,shallowRef,reactive } from 'vue'
import { Inbox,MailPlus } from 'lucide-vue-next'
import { doc,get,post } from '@/core/rpc'
import { storeQuery,storeForm } from '@/core/catalog'
import { exchangeStates } from '@/core/exchange'
import { stamp } from '@/core/format'
import { useList } from '@/core/lists'
import { notify,useAction } from '@/core/notices'
import { workstation } from '@/core/station'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'

interface Correspondence {
  id:string
  case_no?:string
  category:string
  subject:string
  author:string
  state:string
  updated_at:string
  unread:number
  delivery?:{status:string}
  messages:{id:string;direction:string;operator:string;content:string;posted_at:string}[]
}
interface OfficeMessage {
  id:string
  channel:string
  direction:string
  title:string
  operator:string
  created_at:string
  status:string
  payload:{text:string}
  ref?:string
}
const emit=defineEmits<{changed:[]}>()
const categories:Record<string,string>={operations:'日常运营',price:'价格申请',delivery:'货运交接',finance:'财务复核',equipment:'设备维护'}
const office=ref(workstation.role==='hq')
const status=ref('')
const category=ref('')
const draft=reactive({subject:'',case_no:'',category:'operations',message:''})
const drafting=ref(false)
const note=ref('')
const ticket=shallowRef<Correspondence>()
const mail=shallowRef<OfficeMessage>()
const local=useList<Correspondence>('correspondence',()=>({
  ...storeQuery(),state:status.value,category:category.value,
}),{enabled:()=>!office.value})
const central=useList<OfficeMessage>('office/mail',()=>({
  ...storeQuery(),channel:category.value,status:status.value,
}),{enabled:office})
const {perform,working,reason}=useAction()
function switchSide(head:boolean) {
  status.value=''
  office.value=head
}
function draftLetter() {
  Object.assign(draft,{subject:'',case_no:'',category:category.value||'operations',message:''})
  reason.value=''
  drafting.value=true
}
function send() {
  perform(async()=>{
    const result=await post<Correspondence>('correspondence',{...storeForm(),...draft})
    drafting.value=false
    notify('已登记门店函件',result.id)
    local.refresh()
    emit('changed')
  },true)
}
function open(row:Correspondence) {
  perform(async()=>{
    ticket.value=row.unread?await post<Correspondence>(doc('correspondence',row.id,'read'),storeForm())
      :await get<Correspondence>(doc('correspondence',row.id),storeQuery())
    note.value=''
    if(row.unread) local.refresh()
  })
}
function update(mode:'follow'|'close') {
  perform(async()=>{
    ticket.value=await post<Correspondence>(doc('correspondence',ticket.value!.id,mode),{...storeForm(),message:note.value})
    note.value=''
    local.refresh()
    emit('changed')
  },true)
}
function receive() {
  perform(async()=>{
    const result=await post<{received:number}>('correspondence/fetch',storeForm())
    notify('已收取 '+result.received+' 份复函')
    local.refresh()
  })
}
function read(row:OfficeMessage) {
  mail.value=row
  note.value=''
  reason.value=''
}
function reply() {
  perform(async()=>{
    const result=await post<{id:string}>(doc('office/mail',mail.value!.id,'reply'),{...storeForm(),message:note.value})
    notify('复函已发往门店',result.id)
    mail.value=undefined
    central.refresh()
  },true)
}
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="!office" @click="switchSide(false)">本店往来</button>
      <button :aria-pressed="office" @click="switchSide(true)">总部处理</button>
    </div>
    <SearchInput v-if="!office" v-model="local.search.value" placeholder="主题、编号、发函人" @submit="local.find"/>
    <select v-model="category" aria-label="业务类别">
      <option value="">全部业务</option><option v-for="(title,key) in categories" :key="key" :value="key">{{ title }}</option>
    </select>
    <select v-model="status" aria-label="函件状态">
      <option value="">全部状态</option>
      <option v-for="s in office?['open','replied','delivered']:['open','closed']" :key="s" :value="s">{{ exchangeStates[s][0] }}</option>
    </select>
    <template v-if="!office">
      <span class="grow"/>
      <button class="btn" @click="receive" :disabled="working"><Inbox :size="16"/>收取复函</button>
      <button class="btn-primary" @click="draftLetter"><MailPlus :size="16"/>门店发函</button>
    </template>
  </div>
  <RecordSet v-if="!office" :source="local" v-slot="{items}" label="暂无往来函件">
    <table class="grid-table">
      <thead><tr><th>主题 / 编号</th><th>业务类别</th><th>关联单号</th><th>发函人</th><th>最近往来</th><th>状态</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><button class="btn-link" @click="open(r)">{{ r.subject }}</button><span class="aux mono">{{ r.id }}</span></td>
        <td>{{ categories[r.category]||r.category }}</td><td>{{ r.case_no||'—' }}</td><td>{{ r.author }}</td>
        <td class="timestamp">{{ stamp(r.updated_at) }}</td><td><StateTag :value="r.state" :terms="exchangeStates"/></td>
        <td><span class="tag blue" v-if="r.unread">{{ r.unread }} 条未读</span><button class="btn-link" @click="open(r)">查阅</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else :source="central" v-slot="{items}" label="暂无已到达总部的函件">
    <table class="grid-table">
      <thead><tr><th>主题 / 编号</th><th>方向</th><th>类别</th><th>来源</th><th>时间</th><th>状态</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td>{{ r.title }}<span class="aux mono">{{ r.id }}</span></td><td>{{ r.direction==='up'?'门店来函':'总部复函' }}</td>
        <td>{{ categories[r.channel]||r.channel }}</td><td>{{ r.operator }}</td>
        <td class="timestamp">{{ stamp(r.created_at) }}</td><td><StateTag :value="r.status" :terms="exchangeStates"/></td>
        <td><button class="btn-link" @click="read(r)">{{ r.direction==='up'&&r.status==='open'?'处理来函':'查阅' }}</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="drafting" title="门店发函" submit="发送" :pending="working" :error="reason" @submit="send" @close="drafting=false">
    <div class="form-grid">
      <label class="field span-all">主题<input v-model.trim="draft.subject" required autofocus></label>
      <label class="field">业务类别<select v-model="draft.category"><option v-for="(label,k) in categories" :key="k" :value="k">{{ label }}</option></select></label>
      <label class="field">关联单号<input v-model.trim="draft.case_no"></label>
      <label class="field span-all">正文<textarea v-model.trim="draft.message" rows="5" required/></label>
    </div>
  </Modal>
  <Modal v-if="mail" :title="mail.title" :subtitle="mail.id" :submit="mail.direction==='up'&&mail.status==='open'?'发送复函':undefined"
    :pending="working" :error="reason" @submit="reply" @close="mail=undefined">
    <div class="stack">
      <span class="subtle">{{ mail.operator }}　{{ stamp(mail.created_at) }}</span>
      <p v-if="mail.ref" class="mono">{{ mail.ref }}</p>
      <p class="correspondence">{{ mail.payload.text }}</p>
      <label class="field" v-if="mail.direction==='up'&&mail.status==='open'">回复<textarea rows="4" v-model.trim="note" required autofocus/></label>
    </div>
  </Modal>
  <Modal v-if="ticket" :title="ticket.subject" :subtitle="ticket.id" :error="reason" @close="ticket=undefined">
    <div class="stack-wide">
      <div class="row-between">
        <span>关联单据　{{ ticket.case_no||'—' }}</span>
        <StateTag v-if="ticket.delivery" :value="ticket.delivery.status" :terms="exchangeStates"/>
      </div>
      <div v-for="r in ticket.messages" :key="r.id" class="stack-tight">
        <span class="subtle">{{ r.direction==='in'?'总部':'门店' }} · {{ r.operator }}　{{ stamp(r.posted_at) }}</span>
        <p class="correspondence" :class="{incoming:r.direction==='in'}">{{ r.content }}</p>
      </div>
      <label class="field" v-if="ticket.state==='open'">补充内容<textarea rows="3" v-model.trim="note"/></label>
    </div>
    <template v-if="ticket.state==='open'" #actions>
      <button class="btn" @click="update('close')" :disabled="working">归档</button>
      <button class="btn-primary" @click="update('follow')" :disabled="working||!note">补充发函</button>
    </template>
  </Modal>
</template>

<style scoped>
.correspondence { white-space:pre-wrap; overflow-wrap:anywhere; background:var(--light); padding:12px 15px; border-radius:7px }
.incoming { background:var(--mist); color:var(--port) }
</style>
