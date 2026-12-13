<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { stamp, numeric } from '@/core/format'
import { useJump } from '@/core/params'
import { delivery, questions, steps, formats, exportCopy, original,
  type Format,type Proof,type Publication,type Point,type Question } from '@/core/workbooks'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import StateTag from '@/shared/StateTag.vue'
import ProofTable from './ProofTable.vue'
import Compare from './Compare.vue'
import Discussion from './Discussion.vue'

const props=defineProps<{id:string;focus?:Point}>()
const emit=defineEmits<{close:[];changed:[];open:[id:string,focus?:Point]}>()
const jump=useJump()
const base='forms/issues/'+props.id
const {data:r,error,loading,refresh}=useRead<Publication>(base,current())
const proof=useRead<Proof>(base+'/proof',current())
const {perform,working,reason}=useAction()
const format=ref<Format>('xlsx')
const tab=ref('proof')
const tabs=computed(()=>({
  proof:'校样',notes:'批注 '+(r.value?.questions.length||0),
  editions:'编审与补刊',letters:'传阅 '+(r.value?.delivery.length||0),
}))
const action=ref('')
const focus=ref(props.focus)
const heading=ref('')
const point=ref<Point>()
const comparison=ref(false)
const thread=ref('')
const captions:Record<string,string>={
  approve:'签发定稿',return:'退回编报人',reissue:'按原期取数补刊',mark:'添加批注',
}
function mark(p?:Point,caption='整份定稿'){
  point.value=p
  heading.value=caption
  action.value='mark'
}
function locate(q:Question){
  thread.value=''
  focus.value={sheet:q.sheet,position:q.position,field:q.field}
  tab.value='proof'
}
function updated(){
  refresh()
  emit('changed')
}
function process(memo:string) {
  perform(async()=>{
    const op=action.value
    if(op==='mark'){
      const note=await issue<Question>(base+'/questions',{...point.value,subject:memo})
      notify('批注已登记',note.caption)
      tab.value='notes'
    }else if(op==='reissue'){
      const next=await issue<Publication>(base+'/reissue',{memo})
      notify('补刊已交审',next.id)
      emit('changed')
      emit('open',next.id)
      return
    }else{
      const result=await issue<Publication>(base+'/review',{decision:op,memo})
      notify(steps[result.state][0],result.id)
      tab.value='editions'
    }
    updated()
    action.value=''
  },true)
}
function save(){
  if(r.value)perform(()=>exportCopy(original(r.value!),format.value),true)
}
</script>

<template>
  <Modal size="xl" :title="r?.title||'定稿单'" :subtitle="id" :error="action?'':reason" :pending="working"
    @close="emit('close')">
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="actions">
          <StateTag :value="r.state" :terms="steps" dot/>
          <b>{{r.period_from}} 至 {{r.period_to}}</b>
          <span>{{r.pages}} 张表 · {{numeric(r.row_count)}} 行</span>
          <span class="subtle">{{r.prepared}}　{{stamp(r.compiled)}}</span>
          <span class="grow"/>
          <button class="btn-link" @click="mark()">整本批注</button>
          <button class="btn-link" :disabled="!proof.data.value" @click="comparison=true">对照定稿</button>
        </div>
        <nav class="tabs">
          <button v-for="(name,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{name}}</button>
        </nav>
        <AsyncState v-if="tab==='proof'" :loading="proof.loading.value" :error="proof.error.value" @retry="proof.refresh">
          <ProofTable v-if="proof.data.value" :book="proof.data.value" annotate :focus @mark="mark"/>
        </AsyncState>
        <AsyncState v-else-if="tab==='notes'" :empty="!r.questions.length" label="尚未登记批注">
          <div v-for="q in r.questions" :key="q.id" class="surface">
            <div class="paper-control">
              <StateTag :value="q.state" :terms="questions"/>
              <button class="btn-link" @click="locate(q)">{{q.caption}}</button>
              <span class="subtle">{{q.raised_by}}　{{stamp(q.raised_at)}}</span>
              <span class="grow"/>
              <button class="btn-link" @click="thread=q.id">查看往来</button>
            </div>
            <div class="paper-control"><span>{{q.subject}}</span>
              <span v-if="q.answer" class="subtle">{{q.answered_by}}　{{q.answer}}</span>
            </div>
          </div>
        </AsyncState>
        <template v-else-if="tab==='editions'">
          <dl class="stub-list">
            <dt>取数表式</dt><dd>{{r.definition?r.definition+' · 第 '+r.revision+' 版':r.title}}</dd>
            <dt>编报说明</dt><dd>{{r.foreword||'—'}}</dd>
            <dt>审签人</dt><dd>{{r.reviewed||'—'}}　{{stamp(r.decided)}}</dd>
            <dt>审核意见</dt><dd>{{r.decision||'—'}}</dd>
            <template v-if="r.based_on">
              <dt>原刊</dt><dd><button class="btn-link" @click="emit('open',r.based_on)">{{r.based_on}}</button></dd>
            </template>
          </dl>
          <div class="paper-control" v-for="s in r.successors" :key="s.id">
            <button class="btn-link" @click="emit('open',s.id)">{{s.id}}</button>
            <StateTag :terms="steps" :value="s.state"/>
            <span>{{s.foreword}}</span><small>{{s.prepared}}　{{stamp(s.compiled)}}</small>
          </div>
          <div class="actions">
            <button class="btn" @click="action='reissue'">补刊</button>
            <span class="subtle">补刊重新报审，签发后替代原刊。</span>
          </div>
        </template>
        <AsyncState v-else :empty="!r.delivery.length" label="本期尚无传阅回单">
          <div v-for="d in r.delivery" :key="d.id" class="paper-control">
            <StateTag :value="d.state" :terms="delivery"/>
            <b>{{d.recipient}}　{{d.desk}}</b><span>{{d.answer||d.subject}}</span>
            <span class="subtle">{{stamp(d.dispatched)}}</span>
            <button class="btn-link" @click="jump.move('/hq/reports-out',{id:d.id})">查回单</button>
          </div>
        </AsyncState>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <select v-model="format" aria-label="输出类型">
          <option v-for="(name,k) in formats" :key="k" :value="k">{{name}}</option>
        </select>
        <button class="btn" @click="save" :disabled="working">下载定稿</button>
        <span class="grow"/>
        <button class="btn" @click="emit('close')">关闭</button>
        <template v-if="r.state==='review'">
          <button class="btn" @click="action='return'">退回</button>
          <button class="btn-primary" @click="action='approve'">签发</button>
        </template>
        <button v-if="r.state==='approved'" class="btn-primary" @click="jump.move('/hq/reports-out',{issue:r.id})">报送</button>
      </template>
    </template>
  </Modal>
  <OfficeNote v-if="action" :title="captions[action]" :subtitle="action==='mark'?heading:r?.title"
    :prompt="action==='mark'?'批注内容':action==='reissue'?'补刊说明':'审核意见'"
    :pending="working" :error="reason" @close="action=''" @save="process">
    <p v-if="action==='approve'&&r?.questions.some(q=>q.state!=='resolved')" class="subtle">有待答复或尚未办结的批注。</p>
  </OfficeNote>
  <Discussion v-if="thread" :id="thread" @open="locate" @changed="updated" @close="thread=''"/>
  <Compare v-if="comparison&&r&&proof.data.value" :draft="r" :proof="proof.data.value" @close="comparison=false"/>
</template>
