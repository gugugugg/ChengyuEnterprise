<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { Mail, RefreshCw } from 'lucide-vue-next'
import { current, issue, read } from '@/core/district'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { useAction, notify } from '@/core/notices'
import { shop, storeShort } from '@/core/station'
import { stamp, numeric } from '@/core/format'
import { forms, questions, steps, saved, type Index,type Draft,type Design,type Definition,type Workbook,
  type Source,type Question,type Point } from '@/core/workbooks'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import AsyncState from '@/shared/AsyncState.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import Prepare from './Prepare.vue'
import Editor from './Editor.vue'
import Discussion from './Discussion.vue'
import IssueCard from './IssueCard.vue'

const jump=useJump()
const tab=ref(jump.read('view','shelf'))
const id=ref(jump.read('id'))
const marking=ref<Point>()
const revision=ref<Definition>()
const layout=shallowRef<Workbook>()
const detail=shallowRef<Design>()
const decision=ref('')
const question=ref('')
const preview=ref<{title:string;source:Source;previewOnly:boolean;plan:boolean}>()
const defState=ref('')
const recent=ref(true)
const state=ref('')
const from=ref('')
const questionState=ref('')
const memo=ref('')
const menu={shelf:'通用表式',custom:'登记表式',issues:'定稿单',inbox:'批注往来'}
const {data:index,error,loading,refresh}=useRead<Index>('forms',current())
const {working,perform,reason}=useAction()
const designs=useList<Definition>('forms/definitions',current(()=>({
  state:defState.value,current:recent.value?1:undefined,
})))
const drafts=useList<Draft>('forms/issues',current(()=>({month:from.value,state:state.value})))
const topics=useList<Question>('forms/questions',current(()=>({issue:memo.value,state:questionState.value})))
function update(){
  if(tab.value==='shelf')refresh()
  if(tab.value==='custom')designs.refresh()
  if(tab.value==='issues')drafts.refresh()
  if(tab.value==='inbox')topics.refresh()
}
function prepare(title:string,source:Source,previewOnly=false,plan=false) {
  preview.value={title,source,previewOnly,plan}
}
function start(template:string){
  perform(async()=>{
    const book=await read<Workbook>('forms/templates/'+template)
    revision.value=undefined
    layout.value=book
  })
}
function inspect(r:Definition,version=r.revision){
  perform(async()=>{
    detail.value=await read<Design>('forms/definitions/'+r.ref,{revision:version})
  })
}
function edit(d:Design) {
  detail.value=undefined
  revision.value=d
  layout.value=d.layout
}
function review(value:string) {
  perform(async()=>{
    const d=detail.value!
    await issue('forms/definitions/'+d.ref+'/review',{revision:d.revision,decision:decision.value,memo:value})
    notify(decision.value==='approve'?'表式已发布':'草案已退回',d.ref)
    decision.value=''
    detail.value=undefined
    designs.refresh()
  },true)
}
function registered(r:Definition) {
  layout.value=undefined
  tab.value='custom'
  designs.refresh()
  inspect(r)
}
function open(key:string,focus?:Point) {
  question.value=''
  marking.value=focus
  id.value=key
}
function filed(key:string) {
  preview.value=undefined
  tab.value='issues'
  drafts.refresh()
  open(key)
}
function changed() {
  topics.refresh()
  drafts.refresh()
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>工作簿编审</h1><p>{{storeShort(shop)}}　/　编报、定稿与用印交接</p></div>
      <div class="actions">
        <button class="btn" @click="update"><RefreshCw :size="16"/>刷新</button>
        <button class="btn-primary" @click="jump.move('/hq/reports-out')"><Mail :size="16"/>报送与传阅</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(name,k) in menu" :key="k" :aria-pressed="tab===k" @click="tab=k">{{name}}</button>
      </nav>
      <AsyncState v-if="tab==='shelf'" :loading :error @retry="refresh">
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>工作簿</th><th>编制部门</th><th>工作表</th><th>操作</th></tr></thead>
            <tbody><tr v-for="r in index?.templates" :key="r.id">
              <td><b>{{r.title}}</b><p class="subtle">{{r.pages}} 张工作表</p></td>
              <td>{{r.department}}</td><td class="sheet-names">{{r.sheets.join('　/　')}}</td>
              <td><div class="actions">
                <button class="btn btn-small" @click="prepare(r.title,{template:r.id})">编报</button>
                <button class="btn-link" :disabled="working" @click="start(r.id)">另拟表式</button>
              </div></td>
            </tr></tbody>
          </table>
        </div>
      </AsyncState>
      <template v-else-if="tab==='custom'">
        <div class="tools">
          <SearchInput v-model="designs.search.value" placeholder="表式名称或编号" @submit="designs.find"/>
          <select aria-label="表式状态" v-model="defState"><option value="">所有状态</option>
            <option v-for="([name],k) in forms" :key="k" :value="k">{{name}}</option>
          </select>
          <label class="row-tight"><input type="checkbox" v-model="recent">只列最新修订</label>
        </div>
        <RecordSet :source="designs" label="暂无登记表式" hint="从通用表式选择一本，按另拟表式登记。">
          <template #default="{items}">
            <div class="grid-wrap"><table class="grid-table">
              <thead><tr><th>表式 / 版次</th><th>部门</th><th>拟订人</th><th>说明</th><th>状态</th><th/></tr></thead>
              <tbody><tr v-for="r in items" :key="r.ref+r.revision">
                <td><button class="btn-link" @click="inspect(r)">{{r.title}}　·　第 {{r.revision}} 版</button><p class="subtle">{{r.ref}}</p></td>
                <td>{{r.department}}</td><td>{{r.editor}}<p class="subtle">{{stamp(r.created_at)}}</p></td>
                <td class="sheet-names">{{r.note}}</td><td><StateTag :value="r.state" :terms="forms"/></td>
                <td><button class="btn-link" @click="inspect(r)">详情</button></td>
              </tr></tbody>
            </table></div>
          </template>
        </RecordSet>
      </template>
      <template v-else-if="tab==='issues'">
        <div class="tools">
          <SearchInput v-model="drafts.search.value" placeholder="工作簿名称或定稿单号" @submit="drafts.find"/>
          <select aria-label="定稿状态" v-model="state"><option value="">所有状态</option>
            <option v-for="([name],k) in steps" :key="k" :value="k">{{name}}</option>
          </select>
          <label class="field-inline">起期月份<input type="month" v-model="from"></label>
        </div>
        <RecordSet :source="drafts" label="尚未定稿" hint="在编报窗口生成校样后，按定稿交审。">
          <template #default="{items}">
            <div class="grid-wrap"><table class="grid-table">
              <thead><tr><th>定稿单</th><th>期间</th><th>规模</th><th>编报人</th><th>状态</th><th>操作</th></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><button class="btn-link" @click="open(r.id)">{{r.title}}{{r.based_on?' · 补刊':''}}</button>
                  <p class="subtle">{{r.id}}</p></td>
                <td>{{r.period_from}} 至 {{r.period_to}}</td>
                <td>{{r.pages}} 表 · {{numeric(r.row_count)}} 行</td>
                <td>{{r.prepared}}<p class="subtle">{{stamp(r.compiled)}}</p></td>
                <td><StateTag :terms="steps" :value="r.state"/></td>
                <td><button class="btn-link" @click="open(r.id)">{{r.state==='review'?'审核':'查阅'}}</button></td>
              </tr></tbody>
            </table></div>
          </template>
        </RecordSet>
      </template>
      <template v-else>
        <div class="tools">
          <input v-model.trim="memo" type="search" placeholder="指定定稿单号" aria-label="定稿单号">
          <select aria-label="批注状态" v-model="questionState"><option value="">全部批注</option>
            <option v-for="([name],k) in questions" :key="k" :value="k">{{name}}</option>
          </select>
        </div>
        <RecordSet :source="topics" label="尚无批注">
          <template #default="{items}">
            <div class="grid-wrap"><table class="grid-table">
              <thead><tr><th>出处</th><th>提问</th><th>最近答复</th><th>状态</th><th/></tr></thead>
              <tbody><tr v-for="q in items" :key="q.id">
                <td><button class="btn-link" @click="open(q.issue,q)">{{q.title}}</button><p class="subtle">{{q.caption}}</p></td>
                <td class="sheet-names">{{q.subject}}<p class="subtle">{{q.raised_by}} · {{stamp(q.raised_at)}}</p></td>
                <td class="sheet-names">{{q.answer||'—'}}<p v-if="q.answer" class="subtle">{{q.answered_by}} · {{stamp(q.answered_at)}}</p></td>
                <td><StateTag :value="q.state" :terms="questions"/></td>
                <td><button class="btn-link" @click="question=q.id">查看往来</button></td>
              </tr></tbody>
            </table></div>
          </template>
        </RecordSet>
      </template>
    </div>
    <Modal v-if="detail" :title="detail.title" :subtitle="detail.ref+'　第 '+detail.revision+' 版'" size="lg" @close="detail=undefined">
      <div class="stack">
        <div class="actions"><StateTag :terms="forms" :value="detail.state"/>
          {{detail.department}}　{{detail.editor}}　{{stamp(detail.created_at)}}
        </div>
        <p>{{detail.note}}</p>
        <p v-if="detail.response">{{detail.authorized}}　{{detail.response}}　{{stamp(detail.approved_at)}}</p>
        <div v-for="s in detail.layout.sheets" :key="s.code" class="paper-control">
          <b>{{s.name}}</b><span>{{s.columns.filter(c=>!c.hidden).map(c=>c.label).join('　')}}</span>
        </div>
        <div class="actions">选版
          <button class="btn btn-small" v-for="r in detail.editions" :key="r.revision"
            :disabled="r.revision===detail.revision" @click="inspect(detail,r.revision)">
            第 {{r.revision}} 版　{{forms[r.state][0]}}
          </button>
        </div>
      </div>
      <template #actions>
        <button class="btn" @click="edit(detail)">修订</button>
        <button class="btn" @click="prepare(detail.title,saved(detail),!['published','superseded'].includes(detail.state),
          detail.layout.sheets.some(s=>s.source==='performance'))">{{['published','superseded'].includes(detail.state)?'编报':'试排'}}</button>
        <span class="grow"/>
        <template v-if="detail.state==='draft'">
          <button class="btn" @click="decision='return'">退回</button>
          <button class="btn-primary" @click="decision='approve'">发布表式</button>
        </template>
        <button v-else class="btn-primary" @click="detail=undefined">关闭</button>
      </template>
    </Modal>
    <OfficeNote v-if="decision" :title="decision==='approve'?'发布表式':'退回表式'" :subtitle="detail?.title"
      :pending="working" :error="reason" @close="decision=''" @save="review"/>
    <Editor v-if="layout&&index" :layout :index :base="revision" @close="layout=undefined" @saved="registered"/>
    <Prepare v-if="preview" v-bind="preview" @close="preview=undefined" @saved="detail=undefined;filed($event)"/>
    <IssueCard v-if="id" :id :key="id" :focus="marking" @open="open" @changed="changed" @close="id=''"/>
    <Discussion v-if="question" :id="question" @open="open($event.issue,$event)" @changed="changed" @close="question=''"/>
  </section>
</template>

<style scoped>
.sheet-names { max-width: 33em; white-space: normal; line-height: 1.8 }
</style>
