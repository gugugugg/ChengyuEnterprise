<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ArrowRight, ArrowUpRight, CalendarClock, FileInput, Files, GitMerge, GitPullRequest, PencilLine,
  Plus, ScrollText, UserRoundCheck,
} from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { useRows, contains } from '@/core/slice'
import { useJump } from '@/core/params'
import { current, bookName } from '@/core/district'
import {
  caseStates, compared, identity, stepNames, transition, type CaseFile, type Evidence,
} from '@/core/proof'
import { stamp } from '@/core/format'
import { online } from '@/core/station'
import AsyncState from '@/shared/AsyncState.vue'
import LogSteps from '@/shared/LogSteps.vue'
import Modal from '@/shared/Modal.vue'
import Pager from '@/shared/Pager.vue'
import StateTag from '@/shared/StateTag.vue'
import SlipData from '@/shared/SlipData.vue'
import SearchInput from '@/shared/SearchInput.vue'
import ActionForm from './ActionForm.vue'
import CaseReview from './CaseReview.vue'
import Once from './Once.vue'

const props=defineProps<{ code:string }>()
const emit=defineEmits<{ close:[]; changed:[]; open:[id:string] }>()
const jump=useJump()
const base=computed(()=>'settlement-cases/'+props.code)
const {data:doc,error,loading,refresh}=useRead<CaseFile>(base,current())
const active=ref('entries')
const keyword=ref('')
const choice=ref('')
const picked=ref<string[]>([])
const selected=ref<Evidence>()
const number=ref(0)
const attachment=useRead<{title:string; content:unknown; supplied_by:string; added_at:string}>(
  ()=>base.value+'/notes/'+number.value,current(),()=>!!number.value)
const contents=computed(()=>attachment.data.value?.content)
const currentSelection=computed(()=>doc.value?.entries.filter(x=>picked.value.includes(identity(x)))||[])
const {count,page,size,portion}=useRows(()=>doc.value?.entries.filter(x=>contains(keyword.value,x.reference,x.local_key,x.summary,x.heading))||[],15)
const events=computed(()=>[...(doc.value?.history||[])].reverse().map(item=>({
  what:item.action==='state'&&item.current_state?caseStates[item.current_state]?.[0]:stepNames[item.action]||item.action,
  who:item.operator,when:item.changed_at,note:item.note,
  link:item.reference?.startsWith('SD')?item.reference:undefined,
})))
const order=['working','answered','checked','closed','assign','accepted','returned']
const options=computed(()=>[...(doc.value?.next||[])].sort((a,b)=>order.indexOf(a)-order.indexOf(b)))
const editable=computed(()=>!['closed','accepted'].includes(doc.value?.state||''))
function saved(id?:string) {
  if (choice.value==='collect'||choice.value==='notes') active.value='attachments'
  if (choice.value==='split'||choice.value==='combine') picked.value=[]
  choice.value=''
  emit('changed')
  if (id) emit('open',id)
  else refresh()
}
function seeSource() {
  jump.move('/hq/balance',{id:doc.value?.series,run:doc.value?.run_id})
}
</script>

<template>
  <Modal title="办理差异单" :subtitle="code" size="xl" drawer @close="emit('close')">
    <AsyncState :loading="loading&&!doc" :error="error" @retry="refresh">
      <div v-if="doc" class="stack">
        <div class="row-between wrap">
          <h2 class="row-tight wrap">{{doc.title}}<StateTag dot :value="doc.state" :terms="caseStates" /></h2>
          <button class="btn-link" @click="seeSource">{{doc.series}}<ArrowUpRight :size="14" /></button>
        </div>
        <div class="row-wide wrap text">
          <span class="row-tight"><UserRoundCheck :size="16"/>{{doc.responsible||'未分配'}} · {{bookName(doc.department)}}</span>
          <span class="row-tight" :class="{warning:doc.overdue}"><CalendarClock :size="16"/>{{doc.due_date||'未定期限'}}
            <span v-if="doc.overdue">已逾期</span>
          </span>
          <span class="gloss">{{doc.issuer}} 交办于 {{stamp(doc.created_at)}}</span>
        </div>
        <div v-if="doc.recommendation||doc.reason" class="attention-line">
          <p v-if="doc.recommendation">{{doc.recommendation}}</p>
          <p v-if="doc.reason">最近意见　{{doc.reason}}</p>
          <p v-if="doc.remedy">处理措施　{{doc.remedy}}</p>
        </div>
        <div v-if="editable" class="actions">
          <button class="btn" @click="choice='assign'"><PencilLine :size="15" />转交</button>
          <button class="btn" :disabled="!picked.length||picked.length===doc.entries.length" @click="choice='split'">
            <GitPullRequest :size="15"/>拆单
          </button>
          <button class="btn" @click="choice='combine'"><GitMerge :size="15"/>合单</button>
          <button class="btn" @click="choice='notes'"><Plus :size="15"/>添加附件</button>
          <button class="btn" :disabled="!online" @click="choice='collect'"><ScrollText :size="15"/>调阅原单</button>
          <button class="btn-outline" @click="choice='supply'"><FileInput :size="15"/>补交原件</button>
        </div>
        <nav class="tabs compact">
          <button @click="active='entries'" :aria-pressed="active==='entries'">关联项 {{doc.entries.length}}</button>
          <button @click="active='attachments'" :aria-pressed="active==='attachments'">附件 {{doc.attachments.length}}</button>
          <button @click="active='log'" :aria-pressed="active==='log'">办理记录 {{doc.history.length}}</button>
        </nav>
        <template v-if="active==='entries'">
          <div class="tools compact">
            <SearchInput v-model="keyword" placeholder="查询原单号、分表或差异栏目" />
            <span v-if="picked.length" class="accent">已选 {{picked.length}} 项</span>
            <button v-if="picked.length" class="btn-link" @click="picked=[]">清空选择</button>
            <span v-else-if="editable" class="gloss">未指定项目时调取全部原单</span>
          </div>
          <div class="grid-wrap line">
            <table class="grid-table small">
              <thead><tr>
                <th v-if="editable">选取</th><th>分表</th><th>原始编号</th><th>结果</th><th>有差栏目</th><th>查看</th>
              </tr></thead>
              <tbody><tr v-for="item of portion" :key="identity(item)">
                <td v-if="editable"><input type="checkbox" v-model="picked" :value="identity(item)" :aria-label="'选择'+item.local_key"></td>
                <td class="nowrap">{{item.heading}}</td><td class="mono">{{item.local_key}}</td>
                <td><StateTag :value="item.situation" :terms="compared" /></td>
                <td class="min-cell">{{item.summary||'—'}}</td>
                <td><button class="btn-link nowrap" @click="selected=item">核对 <ArrowRight :size="15"/></button></td>
              </tr></tbody>
            </table>
          </div>
          <Pager v-if="count>size" :total="count" v-model="page" v-model:size="size" compact />
          <p v-if="!count" class="pad subtle center">未找到关联项</p>
        </template>
        <section v-else-if="active==='attachments'">
          <div class="body-line" v-for="file in doc.attachments" :key="file.position">
            <button class="btn-link" @click="number=file.position"><Files :size="16"/>{{file.title}}</button>
            <div class="row"><span>{{file.supplied_by}}</span><span class="gloss">{{stamp(file.added_at)}}</span></div>
          </div>
          <p v-if="!doc.attachments.length" class="pad subtle center">本单还没有附件</p>
        </section>
        <LogSteps v-else :events="events" @open="item=>emit('open',item.link!)"/>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="emit('close')">返回</button>
      <span class="grow" />
      <button v-for="(state,i) of options" :key="state" :class="i===0?'btn-primary':'btn'" @click="choice=state">
        {{state==='working'&&doc?.state!=='new'?'重新接办':transition[state]}}
      </button>
    </template>
  </Modal>
  <CaseReview v-if="choice==='checked'&&doc" :doc="doc" @saved="saved()" @close="choice=''" @go="seeSource" />
  <ActionForm v-else-if="choice&&doc" :mode="choice" :doc="doc" :picked="currentSelection"
    @saved="saved" @close="choice=''" />
  <Once v-if="selected" :sheet="selected.sheet" :n="selected.position" @convert="selected=undefined" @close="selected=undefined"/>
  <Modal v-if="number" :title="attachment.data.value?.title||'调阅附件'" size="lg" drawer @close="number=0">
    <AsyncState :error="attachment.error.value" :loading="attachment.loading.value" @retry="attachment.refresh">
      <SlipData v-if="contents&&typeof contents==='object'" :data="contents as Record<string,unknown>" />
      <p v-else class="wrap-any">{{contents}}</p>
    </AsyncState>
  </Modal>
</template>

<style scoped>
.min-cell { min-width: 185px; color: var(--text) }
</style>
