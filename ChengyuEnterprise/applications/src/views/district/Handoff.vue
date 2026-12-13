<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ArrowRight, BookOpenText, CheckCircle2, FileClock, NotebookTabs, Plus, RefreshCw, Send } from 'lucide-vue-next'
import {
  actions, books, bookName, coverage, current, issue, progress as transit, stageAction, stages, transitions,
  type Book, type Dispatch, type Handoff, type Pending, type RegisterStep, type Run, type Stage, type Stream,
} from '@/core/district'
import { useJump } from '@/core/params'
import { useList, useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { numeric, stamp } from '@/core/format'
import { online, shop, storeShort, today } from '@/core/station'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'
import LogSteps from '@/shared/LogSteps.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import HandoffForm from './HandoffForm.vue'
import Mailroom from './Mailroom.vue'
import StreamBoard from './StreamBoard.vue'

const {read,move}=useJump()
const state=ref('')
const selected=ref(read('run'))
const base=computed(()=>selected.value?'handoffs/'+selected.value:'')
const filter=current(()=>({state:state.value}))
const registry=useList<Run>('handoffs',filter,{size:8})
const {data:run,refresh,error,loading}=useRead<Handoff>(base,current())
const eligible=computed(()=>!!run.value && !['draft','retired'].includes(run.value.state))
const pending=useRead<Pending>(()=>base.value+'/pending',current(),eligible)
const history=useList<RegisterStep>(()=>base.value+'/history',current(),{size:8,enabled:()=>!!selected.value})
const {perform,working,reason}=useAction()
const creating=ref(false)
const changing=ref<Stage>()
const attending=ref<Stream>()
const mailroom=ref<InstanceType<typeof Mailroom>>()
const mailAnchor=ref<HTMLElement>()
const result=ref<Dispatch>()
const options=computed(()=>run.value?transitions[run.value.state]:[])
const counts=computed(()=>coverage(run.value))
const changes=computed(()=>pending.data.value?.items.reduce((n,r)=>n+r.changes,0)||0)
const log=computed(()=>history.items.value.map(r=>({
  what:(r.book?bookName(r.book)+' · ':'')+(actions[r.action]||r.action),
  when:r.occurred,who:r.actor,note:r.note && transit[r.note]?.[0] || r.note,link:r.reference?.startsWith('HD')?r.reference:undefined,
})))

watch(registry.data,records=>{
  if (!records || selected.value) return
  selected.value=records.items[0]?.id||''
})
watch(state,()=>{selected.value=''})
watch(selected,()=>{result.value=undefined})
function update() {
  return Promise.all([registry.refresh(),refresh(),pending.refresh(),history.refresh()])
}
function reload() {
  mailroom.value?.reload()
  return update()
}
function save(row:Handoff) {
  creating.value=false
  state.value=''
  registry.page.value=1
  selected.value=row.id
  notify('交接登记已保存',row.id)
  registry.refresh()
}
function open() {
  perform(async()=>{
    await issue(base.value+'/open')
    notify('期初已采集','下一步可递送到区域营业簿')
    await reload()
  })
}
function progress(memo:string) {
  perform(async()=>{
    if (attending.value) {
      const next=attending.value.state==='open'?'paused':'open'
      await issue(base.value+'/books/'+attending.value.book,{state:next,reason:memo})
    } else {
      await issue(base.value+'/state',{state:changing.value,reason:memo})
    }
    changing.value=undefined
    attending.value=undefined
    await update()
    notify('交接进度已更新')
  },true)
}
function send(book?:Book) {
  perform(async()=>{
    result.value=await issue<Dispatch>(base.value+'/run',{book})
    notify('已完成本轮递送',numeric(result.value.posted)+' 张入账')
    await reload()
  })
}
function inspect(book:Book) {
  mailroom.value?.selectVolume(book)
  nextTick(()=>mailAnchor.value?.scrollIntoView({block:'start'}))
}
</script>

<template>
  <section class="work-page">
    <div class="page-heading">
      <div>
        <h1>营业交接</h1>
        <p>{{storeShort(shop)}}　/　{{today}}　·　区域营业簿</p>
      </div>
      <div class="actions">
        <button class="btn" @click="reload"><RefreshCw :size="16" :class="{busy:loading}" />刷新</button>
        <button class="btn-primary" @click="creating=true"><Plus :size="17"/>登记交接</button>
      </div>
    </div>
    <div class="desk-columns left-hand">
      <div class="stack">
        <aside class="surface">
          <div class="desk-title">
            <h3><NotebookTabs :size="17"/>本店各期</h3>
            <select v-model="state" aria-label="交接状态">
              <option value="">全部状态</option>
              <option v-for="([title],key) in stages" :key="key" :value="key">{{title}}</option>
            </select>
          </div>
          <AsyncState :error="registry.error.value" :loading="registry.loading.value && !registry.items.value.length"
              :empty="!registry.items.value.length" label="暂无交接登记" @retry="registry.refresh">
            <div class="desk-index">
              <button v-for="row in registry.items.value" :key="row.id" :aria-current="selected===row.id" @click="selected=row.id">
                <div class="row-between">
                  <strong class="truncate">{{row.label}}</strong>
                  <StateTag :value="row.state" :terms="stages" />
                </div>
                <div class="stub-number">{{row.id}}</div>
                <div class="row-between gloss"><span>{{row.owner}}</span><span>{{row.first_day}} 起</span></div>
              </button>
            </div>
            <Pager v-if="registry.pages.value>1" v-model="registry.page.value" v-model:size="registry.size.value"
              :total="registry.total.value" compact />
          </AsyncState>
        </aside>
        <aside v-if="run" class="surface">
          <div class="desk-title"><h3><FileClock :size="17"/>办理经过</h3></div>
          <div class="pad">
            <LogSteps :events="log" @open="item=>mailroom?.choosePacket(item.link!)" />
          </div>
          <Pager v-if="history.pages.value>1" v-model="history.page.value" v-model:size="history.size.value"
            :total="history.total.value" compact />
        </aside>
      </div>
      <div class="stack-wide">
        <p class="attention-line warn" v-if="!online">门店当前离线，可查留存簿、采集新单并封袋。</p>
        <AsyncState :error="error" :loading="loading&&!run" @retry="refresh">
          <section v-if="!run" class="surface welcome">
            <BookOpenText :size="34" />
            <h2>从本店账簿开始交接</h2>
            <p>取指定首日起的流水和凭证，以开账时的库存和会籍作为期初。开账后可继续营业。</p>
            <div class="examples">
              <div v-for="book in books" :key="book.code">
                <component :is="book.icon" :size="22"/>
                <div><strong>{{book.name}}</strong><span class="aux">{{book.sample}}</span></div>
              </div>
            </div>
            <div><button class="btn-outline" @click="creating=true">选取本期账册<ArrowRight :size="16" /></button></div>
          </section>
          <template v-else>
            <section class="surface">
              <div class="desk-title">
                <h2>{{run.label}} <StateTag :value="run.state" :terms="stages" /></h2>
                <span class="gloss">{{run.owner}}　·　最后更新 {{stamp(run.changed)}}</span>
              </div>
              <div class="pad stack">
                <div v-if="run.state==='draft'" class="attention-line">
                  {{run.first_day}} 起　·　{{run.books.map(r=>r.title).join('、')}}。开账后登记期初和营业变动。
                </div>
                <dl v-else class="paper-band dark">
                  <div><dt>待采集变动</dt><dd>{{numeric(changes)}}</dd></div>
                  <div><dt>待封装</dt><dd>{{numeric(counts.waiting)}}</dd></div>
                  <div><dt>递送中</dt><dd>{{numeric(counts.sealed)}}</dd></div>
                  <div><dt>已入账</dt><dd class="success">{{numeric(counts.posted)}}</dd></div>
                  <div><dt>暂挂</dt><dd>{{numeric(counts.returned)}}</dd></div>
                </dl>
                <p v-if="run.notes" class="subtle">{{run.notes}}</p>
                <p v-if="result" class="row-tight wrap accent">
                  <CheckCircle2 :size="16"/>本次采集 {{numeric(result.collected)}} 张，递送 {{numeric(result.packets)}} 袋，
                  入账 {{numeric(result.posted)}} 张，暂挂 {{numeric(result.held)}} 张。
                </p>
                <div class="row-between wrap">
                  <div class="actions">
                    <button v-for="target in options" :key="target" :disabled="working||(!online&&run.state!=='draft')"
                      :class="target==='retired'?'btn-text':'btn'" @click="reason='';changing=target">{{stageAction[target]}}</button>
                  </div>
                  <button v-if="run.state==='draft'" class="btn-primary" :disabled="working||!online" @click="open">
                    <BookOpenText :size="16" />开账
                  </button>
                  <button v-else-if="eligible" class="btn-primary" :disabled="working || run.state==='paused'||!online" @click="send()">
                    <Send :size="16" :class="{busy:working}" />整批递送
                  </button>
                </div>
              </div>
              <div class="paper-control" v-if="run.state!=='draft'">
                <span class="gloss">追溯首日 {{run.first_day}}　·　{{run.warehouse}}　/　{{run.currency}}</span>
                <div class="actions">
                  <button class="btn-link" @click="move('/hq/balance',{run:run.id})">核对营业账<ArrowRight :size="14"/></button>
                  <button class="btn-link" @click="move('/hq/agency',{run:run.id})">主办通知<ArrowRight :size="14"/></button>
                </div>
              </div>
            </section>
            <StreamBoard v-if="run.state!=='draft'" :document="run" :working="working||!online"
              :pending="pending.data.value" @adjust="s=>{reason='';attending=s}" @inspect="inspect" @transmit="send" />
            <div class="mailroom" ref="mailAnchor" v-if="run.state!=='draft'">
              <Mailroom :run="run" ref="mailroom" :key="run.id" @changed="update" />
            </div>
          </template>
        </AsyncState>
      </div>
    </div>
    <HandoffForm v-if="creating" @saved="save" @close="creating=false" />
    <OfficeNote v-if="changing||attending" :subtitle="run?.label"
      :title="attending ? (attending.state==='open'?'暂停':'恢复')+attending.title :stageAction[changing!]"
      :pending="working" :error="reason" :danger="changing==='retired'" @save="progress"
      @close="attending=undefined;changing=undefined" />
  </section>
</template>

<style scoped>
.welcome { padding: clamp(24px,5vw,70px); display: grid; gap: 16px }
.welcome > .lucide { color: var(--sea) }
.welcome h2 { font-size: 23px }
.welcome p { max-width: 38em; color: var(--text); line-height: 1.8 }
.examples { margin-block: 10px; display: grid; gap: 12px; grid-template-columns: repeat(2,minmax(0,1fr)) }
.examples > div { padding: 17px; display: flex; align-items: center; gap: 14px; background: var(--light); border-radius: 6px }
.examples .lucide { color: var(--port) }
.mailroom { min-width: 0; scroll-margin-top: calc(var(--bar-height) + 15px) }
@media (max-width: 650px) { .examples { grid-template-columns: minmax(0,1fr) } }
</style>
