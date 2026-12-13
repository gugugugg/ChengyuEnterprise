<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Archive, ArrowDownToLine, Send, MailCheck, RefreshCw } from 'lucide-vue-next'
import { bookName, progress, pageTypes, volumes, current, issue, type Book, type Handoff, type Envelope, type Notice } from '@/core/district'
import { stamp, numeric } from '@/core/format'
import { useList } from '@/core/lists'
import { online } from '@/core/station'
import { useAction, notify } from '@/core/notices'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import Modal from '@/shared/Modal.vue'
import Pouch from './Pouch.vue'
import Original from './Original.vue'

const props=defineProps<{ run:Handoff; filter?:Book|'' }>()
const emit=defineEmits<{ changed:[] }>()
const tab=ref<'packets'|'notices'>(props.filter?'notices':'packets')
const book=ref<Book|''>(props.filter||'')
const stage=ref('')
const reference=ref('')
const cmd=ref('')
const record=ref(0)
const envelope=ref('')
const correction=ref<Notice>()
const selected=ref<number[]>([])
const maxRows=ref(400)
const delayed=ref(false)
const signed=ref(true)
const postImmediately=ref(false)
const lastFirst=ref(false)
const batch=ref('')
const {working,perform,reason}=useAction()
const active=computed(()=>!['paused','draft','retired'].includes(props.run.state))
const base=computed(()=>'handoffs/'+props.run.id)
const packets=useList<Envelope>(()=>base.value+'/packets',
  current(()=>({book:book.value,state:stage.value})),{enabled:()=>tab.value==='packets',size:20})
const notices=useList<Notice>(()=>base.value+'/notices',current(()=>({
  book:book.value, state:stage.value, ref:reference.value, batch:batch.value,
})),{enabled:()=>tab.value==='notices',size:20})
const options=computed(()=>tab.value==='packets'?['prepared','sent','posted','held','void']:['waiting','packed','received','posted','held'])
const operations=[
  {name:'collect',title:'采集变动',icon:ArrowDownToLine},
  {name:'pack',title:'封袋',icon:Archive},
  {name:'dispatch',title:'批量投递',icon:Send},
  {name:'confirm',title:'领取回执',icon:MailCheck},
]
function reload() {
  if (tab.value==='packets') packets.refresh()
  else notices.refresh()
}
function runCommand(name:string) {
  reason.value=''
  cmd.value=name
}
function selectVolume(code:Book) {
  tab.value='notices'
  book.value=code
  stage.value=''
  reference.value=''
  batch.value=''
}
function choosePacket(id:string) {
  record.value=0
  envelope.value=id
}
function choosePage(seq:number) {
  envelope.value=''
  record.value=seq
}
async function execute() {
  await perform(async()=>{
    const payload={
      book:book.value||undefined,size:maxRows.value,reverse:lastFirst.value,
      defer:delayed.value,hold_receipt:!signed.value,post:postImmediately.value,
      numbers:cmd.value==='pack'&&selected.value.length ? selected.value:undefined,
    }
    const action=operations.find(o=>o.name===cmd.value)!
    const result=await issue<{count?:number; posted?:number}>(base.value+'/'+action.name,payload)
    notify(action.title+'完成',result.count!=null?'本次处理 '+numeric(result.count):props.run.label)
    cmd.value=''
    selected.value=[]
    reload()
    emit('changed')
  },true)
}
function supplement(entry:Notice) {
  record.value=0
  correction.value=entry
  reason.value=''
}
function replace(memo:string) {
  perform(async()=>{
    const {kind,ref}=correction.value!
    await issue(base.value+'/supplement',{memo,entries:[{kind,ref}]})
    notify('补交原单已加入待封装队列',ref)
    correction.value=undefined
    reload()
    emit('changed')
  },true)
}
watch(tab,()=>{stage.value='';selected.value=[]})
watch(book,()=>{selected.value=[]})
watch(()=>props.filter,code=>{if(code)selectVolume(code)})
defineExpose({selectVolume,reload,choosePacket})
</script>

<template>
  <section class="surface">
    <div class="tabs">
      <button :aria-pressed="tab==='packets'" @click="tab='packets'">封签簿</button>
      <button :aria-pressed="tab==='notices'" @click="tab='notices'">原始页序</button>
      <span class="grow" />
      <button type="button" @click="reload" title="刷新收件情况"><RefreshCw :size="15"/></button>
    </div>
    <div class="tools">
      <select v-model="book" aria-label="移交业务册">
        <option value="">全部业务册</option>
        <option v-for="b in run.books" :value="b.book" :key="b.book">{{b.title}}</option>
      </select>
      <select v-model="stage" aria-label="投递进度">
        <option value="">全部状态</option>
        <option v-for="state in options" :value="state" :key="state">{{progress[state][0]}}</option>
      </select>
      <template v-if="tab==='notices'">
        <select v-model="batch" aria-label="移交来源">
          <option value="">所有来源</option>
          <option v-for="(label,key) in volumes" :key="key" :value="key">{{label}}</option>
        </select>
        <input v-model.trim.lazy="reference" type="search" placeholder="按原单号回查" aria-label="按原单号回查">
      </template>
      <span class="grow" />
      <div class="actions">
        <button v-for="operation of operations" :key="operation.name" class="btn btn-small"
          :disabled="!active||working||(!online&&['dispatch','confirm'].includes(operation.name))"
          @click="runCommand(operation.name)">
          <component :is="operation.icon" :size="15" />{{operation.title}}
          <span v-if="operation.name==='pack'&&selected.length">{{selected.length}}</span>
        </button>
      </div>
    </div>
    <RecordSet v-if="tab==='packets'" :source="packets" label="尚无封签" hint="采集变动后封袋，或使用整批递送。">
      <template #default="{items}">
        <table class="grid-table">
          <thead><tr>
            <th>封签号</th><th>业务册</th><th class="num">页数</th><th>页序范围</th><th>封袋</th><th>进度</th><th>回执</th>
          </tr></thead>
          <tbody>
            <tr v-for="row of items" :key="row.id">
              <td><button class="stub-number" @click="choosePacket(row.id)">{{row.id}}</button>
                <span v-if="row.origin" class="aux">副件 · {{row.origin}}</span></td>
              <td class="nowrap">{{bookName(row.book)}}</td>
              <td class="num">{{numeric(row.entries)}}</td>
              <td class="nowrap">{{row.low_mark}} – {{row.high_mark}}</td>
              <td>{{row.actor}}<span class="aux nowrap">{{stamp(row.created)}}</span></td>
              <td><StateTag :value="row.state" :terms="progress" /></td>
              <td class="nowrap"><span class="mono">{{row.receipt||'—'}}</span>
                <span class="aux" v-if="row.confirmed">{{stamp(row.confirmed)}}</span></td>
            </tr>
          </tbody>
        </table>
      </template>
    </RecordSet>
    <RecordSet v-else :source="notices" label="这里没有原始页" hint="查看其他封装状态或重新采集营业变动。">
      <template #default="{items}">
        <table class="grid-table small">
          <thead><tr>
            <th>封装</th><th>页序</th><th>原单</th><th>种类</th><th>营业日</th><th>来源</th><th>进度</th><th>封签号</th>
          </tr></thead>
          <tbody><tr v-for="row in items" :key="row.seq">
            <td><input type="checkbox" :disabled="row.state!=='waiting'" :value="row.seq" v-model="selected"
              :aria-label="'封装第'+row.seq+'页'"></td>
            <td>{{row.seq}}</td><td><button class="stub-number" @click="choosePage(row.seq)">{{row.ref}}</button></td>
            <td class="nowrap">{{pageTypes[row.kind]}}</td><td class="nowrap">{{row.day}}</td>
            <td>{{volumes[row.batch]}}</td>
            <td><StateTag :value="row.state" :terms="progress" /></td>
            <td><button v-if="row.packet" class="stub-number" @click="choosePacket(row.packet)">{{row.packet}}</button>
              <span v-else>—</span></td>
          </tr></tbody>
        </table>
      </template>
    </RecordSet>
  </section>
  <Pouch v-if="envelope" :code="envelope" @close="envelope=''" @inspect="choosePage"
    @updated="key=>{envelope=key; reload(); emit('changed')}" />
  <Original v-if="record" :run="run.id" :seq="record" @close="record=0" @packet="choosePacket" @supplement="supplement" />
  <OfficeNote v-if="correction" title="补交原始单" :subtitle="correction.ref" prompt="补交原因" confirm="加入交接"
    :pending="working" :error="reason" @close="correction=undefined" @save="replace" />
  <Modal v-if="cmd" size="sm" :title="operations.find(item=>item.name===cmd)?.title||''"
    :subtitle="book?bookName(book):run.label+' · 全部业务册'" submit="开始办理"
    :pending="working" :error="reason" @close="cmd=''" @submit="execute">
    <p v-if="cmd==='collect'">按上次采集位置收取原始单据，并使用每个货号和账户本次最新的余额。</p>
    <div v-if="cmd==='pack'" class="stack">
      <p>{{selected.length?'已选择 '+selected.length+' 张原始页。':'按业务册封装本期所有待寄页。'}}</p>
      <label class="field"><span>每袋页数</span><input type="number" min="1" required v-model.number="maxRows"></label>
    </div>
    <div v-if="cmd==='dispatch'" class="option-group stacked">
      <label class="option"><input type="checkbox" v-model="lastFirst">后封的袋子优先投递</label>
      <label class="option"><input type="checkbox" v-model="delayed">通知地区先收件，稍后登账</label>
      <label class="option"><input type="checkbox" v-model="signed">同时取回执</label>
    </div>
    <label v-if="cmd==='confirm'" class="option">
      <input type="checkbox" v-model="postImmediately">领回执前通知地区处理待登账单据
    </label>
  </Modal>
</template>
