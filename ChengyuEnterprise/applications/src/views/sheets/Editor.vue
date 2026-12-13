<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, Copy, Plus, Trash2 } from 'lucide-vue-next'
import { issue, read } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { columnTypes, type Workbook,type Column,type Definition,type Index,type Sheet } from '@/core/workbooks'
import Modal from '@/shared/Modal.vue'
import Prepare from './Prepare.vue'

const props=defineProps<{layout:Workbook;index:Index;base?:Definition}>()
const emit=defineEmits<{close:[];saved:[r:Definition]}>()
const draft=ref<Workbook>(JSON.parse(JSON.stringify(props.layout)))
for(const part of draft.value.sheets){
  if(part.source==='sales'&&!part.dimensions)part.dimensions=['day']
}
const page=ref(0)
const sheet=computed(()=>draft.value.sheets[page.value])
const refBook=ref('manager')
const lines=ref<Sheet[]>([])
const note=ref('')
const {working,perform,reason}=useAction()
const preview=ref(false)
const editing=ref<Column>()
const newColumn=ref(false)
const active=ref(0)
const insert=ref(false)
const statistics:Record<string,string>={
  overall:'按业务口径',sum:'加总',avg:'均值',min:'最小',max:'最大',median:'中位数',
  count:'计数',distinct:'不同项数',first:'首行',last:'末行',
}
function edit(at?:number) {
  active.value=at??sheet.value.columns.length
  newColumn.value=at===undefined
  editing.value=at===undefined?{key:'',label:'',format:'money'}:{...sheet.value.columns[at]}
}
function commit(){
  sheet.value.columns[active.value]=editing.value!
  editing.value=undefined
}
function shift<T>(arr:T[],index:number,by:number) {
  const [item]=arr.splice(index,1)
  arr.splice(index+by,0,item)
}
function copySheet(s:Sheet) {
  const item:Sheet=JSON.parse(JSON.stringify(s))
  if(item.source==='sales'&&!item.dimensions)item.dimensions=['day']
  let n=1
  while(draft.value.sheets.some(x=>x.code===item.code)){
    n+=1
    item.code=s.code+'-'+n
    item.name=s.name+' '+n
  }
  draft.value.sheets.splice(page.value+1,0,item)
  insert.value=false
  page.value++
}
function list(){
  insert.value=true
  perform(async()=>{
    const r=await read<Workbook>('forms/templates/'+refBook.value)
    lines.value=r.sheets
  },true)
}
function remove(){
  draft.value.sheets.splice(page.value,1)
  page.value=Math.min(page.value,draft.value.sheets.length-1)
}
function save(){
  perform(async()=>{
    const url=props.base?'forms/definitions/'+props.base.ref+'/revise':'forms/definitions'
    const data=await issue<Definition>(url,{form:draft.value,note:note.value,revision:props.base?.revision})
    notify('表式已登记',data.ref+'　版次 '+data.revision)
    emit('saved',data)
  },true)
}
</script>

<template>
  <Modal size="xl" :title="base?'修订表式':'另拟表式'" :subtitle="base?base.ref+' · 取自第 '+base.revision+' 版':'从通用表式起草，可从其他工作簿选入表页。'"
    submit="登记草案" :pending="working" :error="insert?'':reason" @submit="save" @close="emit('close')">
    <div class="stack">
      <div class="form-grid three">
        <label class="field"><span>工作簿名称</span><input v-model.trim="draft.title" required></label>
        <label class="field"><span>编制部门</span><input v-model.trim="draft.department" required></label>
        <label class="field"><span>页脚</span><input v-model.trim="draft.footnote"></label>
      </div>
      <nav class="tabs">
        <button v-for="(s,i) in draft.sheets" :key="s.code" type="button" :aria-pressed="page===i" @click="page=i">{{s.name}}</button>
        <button type="button" @click="list">＋ 插入工作表</button>
      </nav>
      <div class="actions">
        <b>{{index.sources[sheet.source]}}</b><span class="subtle">{{sheet.code}}</span>
        <span class="grow"/>
        <button type="button" class="btn-link" :disabled="!page" @click="shift(draft.sheets,page,-1);page--">前移</button>
        <button type="button" class="btn-link" :disabled="page===draft.sheets.length-1" @click="shift(draft.sheets,page,1);page++">后移</button>
        <button type="button" class="btn-link" @click="copySheet(sheet)"><Copy :size="14"/> 复用此表</button>
        <button type="button" class="btn-link" :disabled="draft.sheets.length===1" @click="remove">移除此表</button>
      </div>
      <div class="form-grid three">
        <label class="field"><span>表名</span><input v-model.trim="sheet.name" required></label>
        <label class="field span-2"><span>表注</span><input v-model.trim="sheet.caption"></label>
      </div>
      <details>
        <summary>取数、分组与标记</summary>
        <div v-if="sheet.source==='sales'" class="sales-picks">
          <span>按所选维度取数</span>
          <label v-for="(label,k) in index.sales_fields" :key="k" class="row-tight">
            <input type="checkbox" v-model="sheet.dimensions" :value="k">{{label}}
          </label>
          <label class="row-tight"><input v-model="sheet.compare" type="checkbox">取上期数据</label>
        </div>
        <div class="form-grid three">
          <label class="field"><span>排序列</span><select v-model="sheet.order_by">
            <option value="">原序</option><option v-for="c in sheet.columns" :key="c.key" :value="c.key">{{c.label}}</option>
          </select></label>
          <label class="field"><span>方向</span><select v-model="sheet.order">
            <option value="asc">升序</option><option value="desc">降序</option>
          </select></label>
          <label class="field"><span>保留前几行</span><input type="number" v-model.number="sheet.top" placeholder="全部"></label>
          <label class="field"><span>列印条件</span><input v-model.trim="sheet.filter" placeholder="[tickets]>0"></label>
          <label class="field"><span>整行标记条件</span><input v-model.trim="sheet.condition" placeholder="[net]<0"></label>
          <label class="row-tight"><input v-model="sheet.ties" type="checkbox">保留并列项</label>
        </div>
        <div class="sales-picks">
          <span>分层小计</span>
          <label v-for="c in sheet.columns" :key="c.key" class="row-tight">
            <input type="checkbox" :checked="sheet.groups?.includes(c.key)"
              @change="sheet.groups=sheet.groups?.includes(c.key)?sheet.groups.filter(k=>k!==c.key):[...(sheet.groups||[]),c.key]">
            {{c.label}}
          </label>
        </div>
      </details>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr><th>顺序</th><th>栏目</th><th>格式</th><th>汇总</th><th>公式或引用</th><th>标记条件</th><th/></tr></thead>
          <tbody><tr v-for="(c,i) in sheet.columns" :key="i">
            <td>
              <button class="btn-icon" type="button" :aria-label="'前移'+c.label" :disabled="!i" @click="shift(sheet.columns,i,-1)"><ArrowUp :size="14"/></button>
              <button class="btn-icon" type="button" :aria-label="'后移'+c.label" :disabled="i===sheet.columns.length-1" @click="shift(sheet.columns,i,1)"><ArrowDown :size="14"/></button>
            </td>
            <td><button class="btn-link" type="button" @click="edit(i)">{{c.label}}</button>
              <p class="subtle">{{c.key}}{{c.hidden?' · 隐藏':''}}</p></td>
            <td>{{columnTypes[c.format]||c.format}}</td>
            <td>{{statistics[c.summary||'']||c.summary||'—'}}</td>
            <td>{{c.expression||'['+c.key+']'}}</td><td>{{c.alert||'—'}}</td>
            <td><button class="btn-icon" type="button" :aria-label="'移除'+c.label"
              :disabled="sheet.columns.length===1" @click="sheet.columns.splice(i,1)"><Trash2 :size="15"/></button></td>
          </tr></tbody>
        </table>
      </div>
      <div class="actions">
        <button type="button" class="btn" @click="edit()"><Plus :size="16"/>增列</button>
        <label class="field grow"><span>修订说明</span><input v-model.trim="note" required></label>
      </div>
    </div>
    <template #leading><button type="button" class="btn" @click="preview=true">试排</button></template>
  </Modal>

  <Modal v-if="editing" :title="newColumn?'新增栏目':'栏目设置'" :subtitle="sheet.name"
    submit="应用" @submit="commit" @close="editing=undefined">
    <div class="form-grid">
      <label class="field"><span>字段名</span><input v-model.trim="editing.key" required></label>
      <label class="field"><span>列标题</span><input v-model.trim="editing.label" required></label>
      <label class="field"><span>格式</span><select v-model="editing.format">
        <option v-for="(label,k) in columnTypes" :key="k" :value="k">{{label}}</option>
      </select></label>
      <label class="field"><span>栏宽</span><input type="number" v-model.number="editing.width" placeholder="自动"></label>
      <label class="field span-all"><span>计算公式</span>
        <input v-model.trim="editing.expression" placeholder="[net]/[tickets]">
        <small>留空时按字段名取值。当前可引用 {{sheet.columns.map(c=>'['+c.key+']').join('　')}}</small>
      </label>
      <label class="field"><span>汇总口径</span>
        <input v-model.trim="editing.summary" list="sheet-statistics" placeholder="选取口径或填写 = 公式">
        <datalist id="sheet-statistics"><option v-for="(name,k) in statistics" :key="k" :value="k">{{name}}</option></datalist>
      </label>
      <label class="field"><span>栏目标记</span><input v-model.trim="editing.alert" placeholder="[net]<0"></label>
      <label class="field span-all"><span>口径说明</span><input v-model.trim="editing.note"></label>
      <label class="row-tight"><input type="checkbox" v-model="editing.bar">栏内显示数据条</label>
      <label class="row-tight"><input type="checkbox" v-model="editing.hidden">仅用于计算</label>
    </div>
  </Modal>
  <Modal v-if="insert" title="从其他工作簿选入" :pending="working" :error="reason" @close="insert=false">
    <div class="stack">
      <label class="field"><span>通用表式</span><select v-model="refBook" @change="list">
        <option v-for="r in index.templates" :key="r.id" :value="r.id">{{r.title}}</option>
      </select></label>
      <div v-for="s in lines" :key="s.code" class="paper-control">
        <b>{{s.name}}</b><span>{{index.sources[s.source]}}</span>
        <button class="btn-link" @click="copySheet(s)">选入</button>
      </div>
    </div>
  </Modal>
  <Prepare v-if="preview" :title="draft.title" :source="{form:draft}" preview-only @close="preview=false"/>
</template>

<style scoped>
summary { cursor: pointer; color: var(--port); font-weight: 550; margin-bottom: 10px }
.sales-picks { display: flex; gap: 8px 14px; flex-wrap: wrap; margin-block: 16px; font-size: 13px }
</style>
