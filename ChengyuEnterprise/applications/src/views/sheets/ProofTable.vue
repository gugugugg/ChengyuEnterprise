<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { MessageSquarePlus } from 'lucide-vue-next'
import { numeric } from '@/core/format'
import { formatCell, type Proof, type Point, type Column, type Line } from '@/core/workbooks'
import Pager from '@/shared/Pager.vue'
import SearchInput from '@/shared/SearchInput.vue'

const props=defineProps<{book:Proof;annotate?:boolean;focus?:Point}>()
const emit=defineEmits<{mark:[point:Point,heading:string]}>()
const selected=ref(props.book.sheets.find(s=>s.code===props.focus?.sheet)?.code||props.book.sheets[0]?.code)
const sheet=computed(()=>props.book.sheets.find(s=>s.code===selected.value))
const columns=computed(()=>sheet.value?.columns.filter(c=>!c.hidden)||[])
const search=ref('')
const alerts=ref(false)
const kind=ref('')
const size=ref(20)
const page=ref(Math.ceil((props.focus?.position||1)/size.value))
const table=ref<HTMLElement>()
const current=ref<Point|undefined>(props.focus)
const chosen=computed(()=>{
  if(!current.value||current.value.sheet!==selected.value)return ''
  const line=current.value.position
  const col=columns.value.find(c=>c.key===current.value?.field)
  return '第 '+line+' 行'+(col?'　'+col.label:'')
})
const flagged=computed(()=>sheet.value?.lines.filter(r=>r.flags?.length).length||0)
const lines=computed(()=>{
  const q=search.value.toLocaleLowerCase()
  return (sheet.value?.lines||[]).map((r,i)=>({r,position:i+1})).filter(({r})=>{
    if(alerts.value&&!r.marked&&!r.flags?.length)return false
    if(kind.value==='total'&&r.kind==='detail')return false
    if(kind.value==='detail'&&r.kind!=='detail')return false
    return !q||r.title?.includes(q)||columns.value.some(c=>
      String(r.data[c.key]??'').toLocaleLowerCase().includes(q))
  })
})
const visible=computed(()=>lines.value.slice((page.value-1)*size.value,page.value*size.value))
const scales=computed(()=>{
  const maxima:Record<string,number>={}
  for(const c of columns.value.filter(x=>x.bar)) {
    let max=0
    for(const r of sheet.value?.lines||[]){
      if(r.kind==='detail')max=Math.max(max,Math.abs(Number(r.data[c.key]||0)))
    }
    maxima[c.key]=max||1
  }
  return maxima
})
function show(line:Line,c:Column,index:number) {
  if(line.title&&index===0&&!c.IsMetric)return line.title
  return formatCell(line.data[c.key],c,sheet.value!.currency)
}
function bar(line:Line,c:Column) {
  if(!c.bar||line.kind!=='detail')return
  const value=Number(line.data[c.key])
  const percent=Math.abs(value)*100/scales.value[c.key]
  return {backgroundImage:'linear-gradient(to right,'+(value<0?'var(--rose)':'var(--foam)')+' '+percent+'%,transparent '+percent+'%)'}
}
function choose(position:number,field?:string) {
  current.value={position,sheet:selected.value,field}
}
function mark(){
  const point=chosen.value?current.value!:{sheet:selected.value}
  emit('mark',point,[sheet.value?.name,chosen.value].filter(Boolean).join(' / '))
}
watch(selected,()=>{
  alerts.value=false
  kind.value=''
  search.value=''
  current.value=undefined
})
watch([selected,search,alerts,kind,size],()=>{page.value=1})
watch(page,()=>table.value?.scrollTo(0,0))
</script>

<template>
  <div v-if="sheet" class="surface manuscript">
    <div class="paper-control">
      <b>{{book.company}}　{{book.period}}</b>
      <small class="subtle">{{book.publisher}} · {{book.at}}　{{book.pages}} 张工作表</small>
    </div>
    <nav class="tabs">
      <button v-for="(s,i) in book.sheets" :key="s.code" :aria-pressed="selected===s.code"
        @click="selected=s.code">{{i+1}}　{{s.name}}</button>
    </nav>
    <div class="tools">
      <SearchInput v-model="search" placeholder="检索本表内容"/>
      <select aria-label="行别" v-model="kind">
        <option value="">所有行</option><option value="detail">明细</option><option value="total">小计、合计</option>
      </select>
      <label class="row-tight"><input v-model="alerts" type="checkbox">只看标记</label>
      <span class="grow"/>
      <span class="subtle">{{sheet.subtitle}}　·　{{sheet.currency}}</span>
    </div>
    <div class="grid-wrap" ref="table">
      <table class="grid-table">
        <thead><tr><th class="num">行</th>
          <th v-for="c in columns" :key="c.key" :class="{num:c.IsMetric}" :title="c.note||c.expression||c.key">{{c.Title||c.label}}</th>
        </tr></thead>
        <tbody><tr v-for="{r,position} in visible" :key="position"
          :class="{summed:r.kind!=='detail',attn:r.marked,focused:chosen&&current?.position===position}">
          <td class="num">
            <button v-if="annotate" class="btn-link" @click="choose(position)">{{position}}</button>
            <span v-else>{{position}}</span>
          </td>
          <td v-for="(c,i) in columns" :key="c.key" :style="bar(r,c)"
            :class="{num:c.IsMetric,signal:r.flags?.includes(c.key)}">
            <button v-if="annotate" class="sheet-cell" @click="choose(position,c.key)"
              :aria-label="'第 '+position+' 行 '+c.label+' '+show(r,c,i)"
              :aria-pressed="!!chosen&&current?.position===position&&current?.field===c.key">
              {{show(r,c,i)||'　'}}
            </button>
            <template v-else>{{show(r,c,i)}}</template>
          </td>
        </tr></tbody>
      </table>
      <p v-if="!visible.length" class="paper-control subtle">本表无符合条件的行</p>
    </div>
    <Pager compact v-model="page" v-model:size="size" :total="lines.length" unit="行"/>
    <div class="paper-control">
      <div class="shrink">
        <p class="subtle">{{sheet.caption||'　'}}</p>
        <small>原始 {{numeric(sheet.source_rows)}} 行　列印明细 {{numeric(sheet.count)}} 行　整行标记 {{numeric(sheet.marked)}} 行　单元格提示涉及 {{flagged}} 行</small>
      </div>
      <div v-if="annotate" class="actions">
        <button v-if="chosen" class="btn-link" @click="current=undefined">{{chosen}}　×</button>
        <button class="btn btn-small" @click="mark"><MessageSquarePlus :size="15"/>{{chosen?'批注选中内容':'批注本表'}}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.manuscript .grid-wrap { max-height: 43vh; overflow: auto }
.manuscript thead th { position: sticky; top: 0; z-index: 1; background: var(--light) }
.manuscript tr.summed td { font-weight: 600; background: var(--mist) }
.manuscript .attn td, .manuscript td.signal { color: var(--copper-dark); background-color: var(--peach) }
.manuscript .focused td { box-shadow: inset 0 -1px var(--sea) }
.sheet-cell { display: block; color: inherit; font: inherit; text-align: inherit; width: 100%; padding: 3px 1px }
.sheet-cell:hover, .sheet-cell[aria-pressed=true] { outline: 2px solid var(--sea); outline-offset: 2px }
</style>
