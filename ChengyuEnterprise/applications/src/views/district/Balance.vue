<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ArrowRight, ArrowUpRight, BookOpenCheck, CheckCircle2, ChevronRight, ClipboardCheck, FileDown, FilePlus2,
  Files, LoaderCircle, RefreshCw, Repeat2, Send, SlidersHorizontal,
} from 'lucide-vue-next'
import { currency, online, shop, storeShort } from '@/core/station'
import { useAction, notify } from '@/core/notices'
import { useRead, useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { current, read, issue, deliver, bookName, type Run, type PackageFile } from '@/core/district'
import { states, countOpen, type Review, type IndexRow, type ActionSummary } from '@/core/proof'
import { numeric, stamp, ratio } from '@/core/format'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import Pager from '@/shared/Pager.vue'
import ComparisonForm from './ComparisonForm.vue'
import Allocation from './Allocation.vue'
import DifferenceRows from './DifferenceRows.vue'
import Trail from './Trail.vue'

const jump=useJump()
const selected=ref(jump.read('id'))
const run=ref(jump.read('run'))
const state=ref('')
const tab=ref('summary')
const decision=ref('')
const compose=ref<'new'|'repeat'>()
const distribute=ref(false)
const chosen=ref('')
const registry=useList<Run>('handoffs',current(),{size:100})
const records=useList<IndexRow>('balance',current(()=>({run_id:run.value,state:state.value})),{size:10})
const address=computed(()=>selected.value?'balance/'+selected.value:'')
const {data:proof,error,loading,refresh}=useRead<Review>(address,current())
const summary=computed(()=>proof.value?.summary)
const desk=useRead<ActionSummary>(()=>address.value+'/progress',current(),()=>!!selected.value)
const {perform,working,reason}=useAction()
const posted=computed(()=>registry.items.value.some(s=>s.state!=='draft'))
const matchPercent=computed(()=>{
  const stats=summary.value
  return stats?ratio(stats.agreed+stats.allowed,stats.compared):0
})
watch(records.data,rows=>{
  if (rows && !selected.value) selected.value=rows.items[0]?.id || ''
})
watch([run,state],()=>{selected.value=''})
watch(selected,()=>{tab.value='summary'})
function update() {
  return Promise.all([records.refresh(),refresh(),desk.refresh()])
}
function created(item:Review) {
  compose.value=undefined
  state.value=''
  records.page.value=1
  selected.value=item.id
  tab.value='summary'
  records.refresh()
  notify('会核底稿已登记',item.id+' · '+item.summary.sheets+' 张分表')
}
function distributed() {
  distribute.value=false
  tab.value='progress'
  update()
}
function print() {
  perform(async()=>{
    deliver(await read<PackageFile>(address.value+'/print',{format:'xlsx'}))
  })
}
function sign(memo:string) {
  perform(async()=>{
    await issue(address.value+'/sign',{memo,decision:decision.value})
    decision.value=''
    notify('已保存复阅意见',selected.value)
    await update()
  },true)
}
function cases(id?:string) {
  jump.move('/hq/disputes',{series:selected.value,id})
}
</script>

<template>
  <div class="work-page">
    <header class="page-heading">
      <div>
        <h1>会核底稿</h1>
        <p>{{storeShort(shop)}}　/　{{currency}}　·　营业交接核对与复查</p>
      </div>
      <div class="actions">
        <button class="btn" @click="jump.move('/hq/disputes')"><Files :size="16"/>差异单</button>
        <button class="btn" @click="update"><RefreshCw :size="16" :class="{busy:loading}" />刷新</button>
        <button class="btn-primary" :disabled="!online||!posted" @click="compose='new'">
          <FilePlus2 :size="16"/>编制底稿
        </button>
      </div>
    </header>
    <div class="tools compact">
      <select v-model="run" aria-label="按交接期筛选">
        <option value="">全部营业交接</option>
        <option v-for="r in registry.items.value" :key="r.id" :value="r.id">{{r.label}} · {{r.id}}</option>
      </select>
      <select v-model="state" aria-label="复阅意见">
        <option value="">全部状态</option>
        <option v-for="([label],key) of states" :key="key" :value="key">{{label}}</option>
      </select>
      <span class="grow" />
      <button class="btn-link" @click="jump.move('/hq/handoff',{run:run||proof?.run_id})">查看营业交接 <ArrowUpRight :size="14" /></button>
    </div>
    <div class="desk-columns left-hand">
      <aside class="surface">
        <div class="desk-title">
          <h3><BookOpenCheck :size="17" />历次会核</h3><span class="gloss">{{records.total.value}} 册</span>
        </div>
        <AsyncState :loading="records.loading.value&&!records.items.value.length" :error="records.error.value"
          :empty="!records.items.value.length" label="暂无底稿" @retry="records.refresh">
          <div class="desk-index">
            <button v-for="item of records.items.value" :key="item.id" :aria-current="selected===item.id" @click="selected=item.id">
              <div class="row-between">
                <strong class="truncate">{{item.heading}}</strong>
                <StateTag :value="item.state" :terms="states" />
              </div>
              <div class="stub-number">{{item.id}}</div>
              <div class="row-between gloss">
                <span>{{stamp(item.began)}}</span>
                <span v-if="item.summary.disputes" class="warning">{{item.summary.disputes}} 组有差</span>
                <span v-else class="success">无待查项</span>
              </div>
            </button>
          </div>
        </AsyncState>
        <Pager v-if="records.pages.value>1" v-model="records.page.value" v-model:size="records.size.value" compact :total="records.total.value"/>
      </aside>
      <div class="stack-wide">
        <AsyncState :loading="loading&&!proof" :error="error" @retry="refresh">
          <section v-if="!proof" class="surface empty-state">
            <ClipboardCheck :size="38"/>
            <h2>{{posted?'核对门店账和区域账':'请先开立交接簿'}}</h2>
            <p>{{posted?'按原单、商品、科目或营业日核对，交接期间可多次复查。':'本店开账后会在这里列出可核对的业务册。'}}</p>
            <button v-if="posted" class="btn-outline" @click="compose='new'" :disabled="!online">选择分表</button>
            <button v-else class="btn-outline" @click="jump.move('/hq/handoff')">去登记交接</button>
          </section>
          <template v-else-if="summary">
            <section class="surface">
              <div class="desk-title">
                <div>
                  <h2 class="row-tight wrap">{{proof.heading}} <StateTag :value="proof.state" :terms="states" /></h2>
                  <p class="gloss period">{{proof.first_day}} 至 {{proof.last_day}}　·　初核 {{proof.operator}}</p>
                </div>
                <div class="actions">
                  <button class="btn" :disabled="working" @click="print">
                    <LoaderCircle v-if="working" class="busy" :size="16"/><FileDown v-else :size="16"/>下载会核册
                  </button>
                  <button class="btn-outline" :disabled="!online" @click="compose='repeat'"><Repeat2 :size="16"/>复核</button>
                </div>
              </div>
              <div class="pad">
                <dl class="paper-band dark">
                  <div><dt>比较组数</dt><dd>{{numeric(summary.compared)}}</dd></div>
                  <div><dt>相符</dt><dd class="success">{{numeric(summary.agreed)}}</dd></div>
                  <div><dt>容许尾差</dt><dd>{{numeric(summary.allowed)}}</dd></div>
                  <div><dt>有差待查</dt><dd :class="{copper:summary.disputes}">{{numeric(summary.disputes)}}</dd></div>
                  <div><dt>符合口径</dt><dd>{{matchPercent}}<span>%</span></dd></div>
                </dl>
              </div>
              <div class="paper-control">
                <div class="row-tight wrap">
                  <span class="subtle">未分办</span><strong>{{numeric(summary.unassigned)}} 项</strong>
                  <span class="rule" />
                  <button class="btn-link" @click="cases()">在办 {{numeric(summary.open_cases)}} 单 <ArrowRight :size="14" /></button>
                </div>
                <div class="actions">
                  <button v-if="summary.unassigned" class="btn-primary" @click="distribute=true"><Send :size="15" />分办差异</button>
                  <button v-else class="btn" @click="decision='confirmed';reason=''"><CheckCircle2 :size="16" />复阅签字</button>
                </div>
              </div>
            </section>
            <section class="surface">
              <nav class="tabs">
                <button :aria-pressed="tab==='summary'" @click="tab='summary'">分表核对 <span class="tally">{{proof.sheets.length}}</span></button>
                <button :aria-pressed="tab==='progress'" @click="tab='progress'">办理进度</button>
                <button v-if="proof.previous" :aria-pressed="tab==='movement'" @click="tab='movement'">复查变化</button>
                <button :aria-pressed="tab==='control'" @click="tab='control'">取数口径</button>
              </nav>
              <div class="grid-wrap" v-if="tab==='summary'">
                <table class="grid-table">
                  <thead><tr>
                    <th>分表</th><th class="num">比较</th><th class="num">相符</th><th class="num">容许</th>
                    <th class="num">仅左</th><th class="num">仅右</th><th class="num">重号</th><th class="num">差额</th>
                    <th class="num">待查</th>
                  </tr></thead>
                  <tbody>
                    <tr v-for="sheet of proof.sheets" :key="sheet.id">
                      <td><button class="btn-link nowrap" @click="chosen=sheet.id">{{sheet.heading}}</button>
                        <span class="aux">{{bookName(sheet.book)}}</span></td>
                      <td class="num">{{numeric(sheet.n_compared)}}</td>
                      <td class="num">{{numeric(sheet.n_agreed)}}</td>
                      <td class="num">{{numeric(sheet.n_allowed)}}</td>
                      <td class="num">{{numeric(sheet.n_missing)}}</td>
                      <td class="num">{{numeric(sheet.n_added)}}</td>
                      <td class="num">{{numeric(sheet.n_repeated)}}</td>
                      <td class="num">{{numeric(sheet.n_changed)}}</td>
                      <td class="num">
                        <button class="entry" :class="{has:countOpen(sheet)}" @click="chosen=sheet.id">
                          {{numeric(countOpen(sheet))}} <ChevronRight :size="14"/>
                        </button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-else-if="tab==='control'" class="grid-wrap">
                <table class="grid-table small">
                  <thead><tr><th>核对项</th><th>左表</th><th>右表</th><th>口径</th><th>比较单位</th></tr></thead>
                  <tbody>
                    <tr v-for="sheet of proof.sheets" :key="sheet.id">
                      <td><button class="btn-link nowrap" @click="chosen=sheet.id">{{sheet.heading}}</button></td>
                      <td>{{sheet.premises}} <span class="aux">{{numeric(sheet.n_source)}} 行</span></td>
                      <td>{{sheet.opposing}} <span class="aux">{{numeric(sheet.n_target)}} 行</span></td>
                      <td>{{sheet.basis}}</td>
                      <td>{{sheet.controls.keys.map(x=>x.label).join(' · ')}}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <Trail v-else-if="tab==='movement'" :key="proof.id" :comparison="proof.id" @case="cases" @visit="id=>selected=id"/>
              <AsyncState v-else :loading="desk.loading.value" :error="desk.error.value" :empty="!desk.data.value?.items.length"
                label="本册尚未交办" @retry="desk.refresh">
                <div class="grid-wrap">
                  <table class="grid-table">
                    <thead><tr>
                      <th>分册</th><th>经办人</th><th class="num">领单</th><th class="num">待接</th><th class="num">办理中</th>
                      <th class="num">已查</th><th class="num">逾期</th><th class="num">结案</th>
                    </tr></thead>
                    <tbody><tr v-for="(item,i) in desk.data.value?.items" :key="i">
                      <td>{{bookName(item.department)}}</td><td>{{item.responsible||'待定'}}</td>
                      <td class="num">{{item.received}}</td><td class="num">{{item.waiting}}</td>
                      <td class="num">{{item.processing}}</td><td class="num">{{item.checked}}</td>
                      <td class="num" :class="{warning:item.late}">{{item.late||0}}</td>
                      <td class="num">{{item.finished+item.accepted}}</td>
                    </tr></tbody>
                  </table>
                </div>
                <div class="paper-control">
                  <span class="gloss">照录的差异单一并计入结案</span>
                  <button class="btn-link" @click="cases()">查阅本期差异单 <ArrowRight :size="15"/></button>
                </div>
              </AsyncState>
            </section>
            <section class="surface pad stack">
              <p v-if="proof.notes" class="text">{{proof.notes}}</p>
              <div class="row-between wrap">
                <span v-if="proof.reviewed_by" class="text wrap-any">{{proof.reviewed_by}}　{{stamp(proof.reviewed_at)}}　{{proof.decision}}</span>
                <span v-else class="gloss">尚未填写复阅意见</span>
                <button class="btn-link" @click="decision='follow';reason=''">记录复阅意见</button>
              </div>
              <div v-if="proof.next.length || proof.previous" class="row wrap">
                <button v-if="proof.previous" class="stub-number" @click="selected=proof.previous!">原次 {{proof.previous}}</button>
                <button v-for="item in proof.next" :key="item.id" class="stub-number" @click="selected=item.id">复查 {{item.id}}</button>
              </div>
            </section>
          </template>
        </AsyncState>
      </div>
    </div>
    <ComparisonForm v-if="compose" :run="run" :base="compose==='repeat'?proof:undefined"
      @close="compose=undefined" @created="created" />
    <Allocation v-if="distribute&&proof" :record="proof" @close="distribute=false" @saved="distributed" />
    <DifferenceRows v-if="chosen" :sheet="chosen" :series="selected" @close="chosen=''" @open="cases" @changed="update" />
    <OfficeNote v-if="decision" title="填写复阅意见" :subtitle="selected" :pending="working" :error="reason"
      @save="sign" @close="decision=''">
      <label class="field">
        <span>处理方式</span>
        <select v-model="decision">
          <option value="confirmed">确认</option><option value="follow">继续跟踪</option><option value="returned">退回</option>
        </select>
      </label>
    </OfficeNote>
  </div>
</template>

<style scoped>
.entry { display:inline-flex; align-items:center; gap:4px; padding:5px 7px; color: var(--quiet) }
.entry.has { background:var(--peach); color:var(--copper-dark); font-weight:var(--strong) }
.entry:hover { outline:1px solid currentColor }
.period { margin-top: 6px }
.copper { color: #ffc097 }
</style>
