<script setup lang="ts">
import { computed, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { columns, marks, subjects, transfer, verdicts, type BookRow, type CheckRow, type RecordBook } from '@/core/register'
import { numeric, stamp } from '@/core/format'
import { useList, useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { useJump } from '@/core/params'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import StateTag from '@/shared/StateTag.vue'
import SlipData from '@/shared/SlipData.vue'
import ChangeList from './ChangeList.vue'
import LineReview from './LineReview.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{changed:[];close:[]}>()
const jump=useJump()
const path='register/booklets/'+props.id
const {data:book,loading,error,refresh}=useRead<RecordBook>(path,current())
const {working,reason,perform}=useAction()
const page=ref('cover')
const line=ref(0)
const row=ref<BookRow>()
const outcome=ref('')
const flag=ref('')
const action=ref('')
const selected=ref<number[]>([])
const picked=ref<number[]>([])
const repeat=ref(false)
const hold=ref(false)
const review=useList<CheckRow>(path+'/review',current(()=>({flag:flag.value,outcome:outcome.value})),{
  enabled:()=>page.value==='review',size:15,
})
const entries=useList<BookRow>(path+'/rows',current(),{enabled:()=>page.value==='entries',size:15})
const reviewing=computed(()=>['checking','issued'].includes(book.value?.status||''))
const shipping=computed(()=>['draft','sealed','delivering'].includes(book.value?.status||''))
const amendments=computed(()=>book.value?.central?.counts.find(r=>r.flag==='amendment'&&r.outcome==='check')?.n||0)
const sent=computed(()=>book.value?.parts.reduce((n,r)=>n+r.received,0)||0)
const flags:Record<string,string>={
  known:'同号同档',amendment:'同号有变',contact:'相关编号',title:'同名',repeated:'簿内重复',
}
const decisions:Record<string,string>={issue:'核发本簿',assent:'会签同号修订',withdraw:'撤回交接簿'}
function open(b:BookRow){
  row.value=b
  line.value=b.line_no
}
function reset(){
  line.value=0
  row.value=undefined
  reason.value=''
  action.value=''
}
function latest(){
  refresh()
  if(page.value==='entries')entries.refresh()
  if(page.value==='review')review.refresh()
}
function updated(){
  reset()
  latest()
  emit('changed')
}
function proceed(name:string,memo?:string){
  perform(async()=>{
    const values:Record<string,unknown>={memo}
    if(name==='withdraw')values.reason=memo
    if(name==='deliver'){
      if(selected.value.length)values.parts=selected.value
      values.repeat=repeat.value
      values.hold=hold.value
    }
    if(name==='assent'&&picked.value.length)values.lines=picked.value
    const result=await issue<{status?:string;assented?:number}>(path+'/'+name,values)
    const detail=name==='assent'?'已签署 '+numeric(result.assented)+' 行':book.value?.title
    notify(marks[name]+'完成',detail)
    selected.value=[]
    picked.value=[]
    hold.value=false
    repeat.value=false
    if(result.status==='checking')page.value='review'
    if(['issued','void','sealed','delivering'].includes(result.status||''))page.value='cover'
    updated()
  },true)
}
function showChanges(old:string,amended:string) {
  const before=JSON.parse(old)
  const after=JSON.parse(amended)
  const keys=Object.keys(after).filter(k=>JSON.stringify(after[k])!==JSON.stringify(before[k]))
  return Object.fromEntries(keys.map(k=>[k,{old:before[k],new:after[k]}]))
}
</script>

<template>
  <Modal :title="book?.title||'交接簿'" :subtitle="id" size="xl" drawer :pending="working"
      :error="action?'':reason" @close="emit('close')">
    <template #extra><button class="btn-icon" aria-label="刷新交接簿" @click="latest"><RefreshCw :size="16"/></button></template>
    <AsyncState :loading="loading&&!book" :error="error" @retry="refresh">
      <div class="stack" v-if="book">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :terms="transfer" :value="book.status"/>
            <span>{{subjects[book.family]}}　·　{{book.source==='chain'?'连锁主档':book.source}}　·　{{book.as_of}}</span>
          </div>
          <span class="gloss">{{numeric(book.expected)}} 行　{{book.label}}</span>
        </div>
        <nav class="tabs">
          <button :aria-pressed="page==='cover'" @click="page='cover'">封面与递送</button>
          <button :aria-pressed="page==='entries'" @click="page='entries'">交接行</button>
          <button v-if="reviewing" :aria-pressed="page==='review'" @click="page='review'">复核表</button>
          <button :aria-pressed="page==='records'" @click="page='records'">办理记录</button>
        </nav>
        <template v-if="page==='cover'">
          <dl class="paper-band dark">
            <div><dt>交接行</dt><dd>{{numeric(book.expected)}}</dd></div>
            <div><dt>卷数</dt><dd>{{numeric(Math.ceil(book.expected/book.part_rows))}}</dd></div>
            <div><dt>中心收讫</dt><dd>{{numeric(book.central?.received??sent)}}</dd></div>
            <div><dt>待复核</dt><dd>{{reviewing?numeric(book.central?.pending):'—'}}</dd></div>
          </dl>
          <div class="split-fields">
            <dl class="slip-rows">
              <dt>交接人</dt><dd>{{book.collector}}</dd>
              <dt>登记</dt><dd>{{stamp(book.collected_at)}}</dd>
              <dt>来件</dt><dd>{{book.file_name||'本店抽取'}}</dd>
              <dt>每卷</dt><dd>{{numeric(book.part_rows)}} 行</dd>
            </dl>
            <dl class="slip-rows">
              <dt>封卷</dt><dd>{{stamp(book.sealed_at)}}</dd>
              <dt>送审</dt><dd>{{stamp(book.submitted_at)}}</dd>
              <dt>核发</dt><dd>{{stamp(book.confirmed_at)}}</dd>
              <dt>签发人</dt><dd>{{book.confirmed_by||'—'}}</dd>
            </dl>
          </div>
          <p v-if="book.notes" class="gloss">{{book.notes}}</p>
          <details class="record" v-if="Object.keys(book.criteria).length"><summary>抽取条件</summary>
            <SlipData :data="book.criteria" :fields="columns"/>
          </details>
          <div class="surface" v-if="reviewing&&book.central">
            <div class="section-heading"><h3>中心复核</h3><button class="btn-link" @click="page='review'">查复核表</button></div>
            <div class="body-line wrap">
              <button class="btn" v-for="r in book.central.counts" :key="r.outcome+r.flag"
                @click="outcome=r.outcome;flag=r.flag||'';page='review'">
                {{verdicts[r.outcome]?.[0]||r.outcome}} {{flags[r.flag]}} · {{numeric(r.n)}}
              </button>
            </div>
          </div>
          <section v-if="book.parts.length" class="surface">
            <header class="section-heading"><h3>卷次</h3><span class="gloss">{{numeric(sent)}} 行已有回执</span></header>
            <div class="grid-wrap">
              <table class="grid-table small">
                <thead><tr><th>卷号</th><th>起讫行</th><th class="num">已收</th><th>回执时间</th></tr></thead>
                <tbody><tr v-for="part in book.parts" :key="part.part_no">
                  <td><label class="row-tight">
                    <input v-if="shipping" type="checkbox" v-model="selected" :value="part.part_no">
                    第 {{part.part_no}} 卷
                  </label></td>
                  <td>{{part.begin_line}} – {{part.end_line}}</td><td class="num">{{part.received}}</td>
                  <td>{{stamp(part.updated_at)}}</td>
                </tr></tbody>
              </table>
            </div>
            <div class="body-line wrap" v-if="shipping">
              <span class="gloss">{{selected.length?'递送勾选的 '+selected.length+' 卷':'未选卷时递送全部余卷'}}</span>
              <label class="row-tight"><input type="checkbox" v-model="repeat">重发已收卷</label>
              <label class="row-tight"><input type="checkbox" v-model="hold">暂缓送审</label>
            </div>
          </section>
        </template>
        <div v-if="page==='entries'" class="surface">
          <div class="tools">
            <SearchInput v-model="entries.search.value" @submit="entries.find" placeholder="原编号或题名"/>
            <span class="gloss" v-if="book.status==='draft'">可逐条核对并勘误，封卷后移交复核。</span>
          </div>
          <RecordSet :source="entries" compact>
            <template #default="{items}">
              <table class="grid-table">
                <thead><tr><th>行号</th><th>原编号</th><th>题名</th><th>随附原表</th><th></th></tr></thead>
                <tbody><tr v-for="r in items" :key="r.line_no">
                  <td>{{r.line_no}}</td><td class="mono">{{r.source_no}}</td><td>{{r.title}}</td>
                  <td>{{r.source_sheet?'有':'—'}}</td><td><button class="btn-link" @click="open(r)">{{book.status==='draft'?'核对勘误':'调阅'}}</button></td>
                </tr></tbody>
              </table>
            </template>
          </RecordSet>
        </div>
        <div v-if="page==='review'" class="surface">
          <div class="tools">
            <SearchInput v-model="review.search.value" @submit="review.find" placeholder="原号、题名或归档依据"/>
            <select v-model="outcome" aria-label="复核结论"><option value="">全部结论</option>
              <option v-for="([name],key) in verdicts" :key="key" :value="key">{{name}}</option>
            </select>
            <select v-model="flag" aria-label="相关记录"><option value="">全部情况</option>
              <option v-for="(name,key) in flags" :key="key" :value="key">{{name}}</option>
            </select>
          </div>
          <RecordSet :source="review" compact>
            <template #default="{items}">
              <table class="grid-table small">
                <thead><tr><th>行号</th><th>来件</th><th>本店编号</th><th>关联</th><th>结论</th><th>签署人</th><th></th></tr></thead>
                <tbody>
                  <tr v-for="r in items" :key="r.seq">
                    <td><label class="row-tight">
                      <input v-if="book.status==='checking'&&r.outcome==='check'&&r.flag==='amendment'"
                        v-model="picked" type="checkbox" :value="r.line_no">
                      {{r.line_no}}
                    </label></td>
                    <td>{{r.source_title}}<p class="subtle mono">{{r.source_no}}</p></td>
                    <td>{{r.local_no||'—'}}<p class="subtle" v-if="r.revision">第 {{r.revision}} 版</p></td>
                    <td>{{flags[r.flag]||r.flag||'—'}}</td>
                    <td><StateTag :terms="verdicts" :value="r.outcome"/></td><td>{{r.checked_by||'—'}}</td>
                    <td><button class="btn-link" @click="line=r.line_no">{{book.status==='checking'?'复核':'查看'}}</button></td>
                  </tr>
                </tbody>
              </table>
            </template>
          </RecordSet>
        </div>
        <template v-if="page==='records'">
          <article class="surface" v-for="r in book.history" :key="r.seq">
            <header class="section-heading">
              <h3>{{marks[r.kind]||r.kind}} {{r.line_no?' · 第 '+r.line_no+' 行':''}}</h3>
              <span class="gloss">{{r.clerk}}　{{stamp(r.occurred_at)}}</span>
            </header>
            <p class="body-line">{{r.description||'—'}}</p>
            <ChangeList v-if="r.original&&r.amended" :changes="showChanges(r.original,r.amended)" left="原文" right="勘误"/>
          </article>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="book&&!working">
        <button class="btn-link" v-if="shipping||book.status==='checking'" @click="action='withdraw'">撤回</button>
        <span class="grow"></span>
        <button class="btn" v-if="book.status==='draft'" @click="proceed('seal')">仅封卷</button>
        <button class="btn-primary" v-if="shipping" @click="proceed('deliver')">{{book.status==='draft'?'封卷并递送':'递送并办理'}}</button>
        <template v-if="book.status==='checking'">
          <button v-if="amendments" class="btn" @click="action='assent'">会签同号修订 · {{picked.length||amendments}}</button>
          <button class="btn-primary" @click="action='issue'">核发本簿</button>
        </template>
        <template v-if="book.status==='issued'">
          <button class="btn" @click="jump.move('/hq/master',{family:book.family})">查主档</button>
          <button class="btn-primary" @click="jump.move('/hq/editions',{family:book.family})">柜组领册</button>
        </template>
      </template>
      <span v-else-if="working">正在办理…</span>
    </template>
  </Modal>
  <LineReview v-if="line&&book" :path="path" :line="line" :row="row" :status="book.status" @close="reset" @changed="updated"/>
  <OfficeNote v-if="action" :title="decisions[action]" :subtitle="book?.title" :pending="working"
    :danger="action==='withdraw'" :error="reason" @close="reset" @save="proceed(action,$event)">
    <p v-if="action==='assent'" class="gloss">{{picked.length?'选中 '+picked.length+' 行':'本簿全部 '+amendments+' 行同号修订'}}将按提案更新。</p>
    <p v-else-if="action==='issue'" class="gloss">中心尚待复核 {{book?.central?.pending}} 行。核发完成后门店可领册。</p>
  </OfficeNote>
</template>
