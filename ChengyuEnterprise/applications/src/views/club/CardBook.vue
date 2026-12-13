<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { Download,FileSpreadsheet,Upload } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useRows } from '@/core/slice'
import { type Member } from '@/core/club'
import { saveBlob,saveSheet } from '@/core/export'
import { storeForm,storeQuery } from '@/core/catalog'
import { currency,shop } from '@/core/station'
import { money,numeric,stamp } from '@/core/format'
import { useAction,notify } from '@/core/notices'
import { doc,get,post } from '@/core/rpc'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Pager from '@/shared/Pager.vue'
import DocRef from '@/shared/DocRef.vue'
import Ask from '@/shared/Ask.vue'

interface Card extends Pick<Member,'tier'|'points'|'balance'|'name'|'phone'> {
  number:string
  position:number
  current_id:string|null
  diff?:Record<string,{account:string|number;card:string|number}>
}
interface ErrorRow {
  position:number
  reason:string
}
interface Report {
  totals:{count:number;points:number;cash:number;duplicates:number[][]}
  accepted:Card[]
  errors:ErrorRow[]
}
interface Batch {
  id:string
  source:string
  created_at:string
  entries:number
  added:number
  changed:number
  matched:number
  rejected:number
  details:{new:string[];different:string[];matched:string[];errors:ErrorRow[]}
}
type FilePayload={content:string}|{csv:string}
const props=defineProps<{members:Member[]}>()
const emit=defineEmits<{close:[];saved:[]}>()
const tab=ref(props.members.length?'export':'read')
const encoding=ref('utf-8')
const file=shallowRef<File>()
const report=shallowRef<Report>()
const batch=shallowRef<Batch>()
const body=shallowRef<FilePayload>()
const {reason,working,perform}=useAction()
const confirm=ref(false)
const mode=ref('new')
const state=ref('')
const csv=computed(()=>file.value?.name.toLowerCase().endsWith('.csv'))
const labels:Record<string,string>={tier:'等级',phone:'手机',points:'积分',name:'姓名',balance:'余额'}
const progress:Record<string,string>={new:'新增',different:'有差异',same:'一致'}
const imports=useList<Batch>('club/cards/imports',storeQuery,{enabled:()=>tab.value==='log',size:10})
const added=computed(()=>report.value?.accepted.filter(r=>!r.current_id).length||0)
const different=computed(()=>report.value?.accepted.filter(r=>status(r)==='different').length||0)
function status(card:Card) {
  return !card.current_id?'new':Object.keys(card.diff||{}).length?'different':'same'
}
const {page,size,count,portion}=useRows(()=>report.value?.accepted.filter(r=>!state.value||status(r)===state.value)||[],10)
function change(key:string) {
  tab.value=key
  reason.value=''
}
function choose(e:Event) {
  file.value=(e.target as HTMLInputElement).files?.[0]
  report.value=undefined
  reason.value=''
}
function template() {
  saveSheet('会员制卡清单',['number','store_id','name','phone','tier','points','yuan','birthday','id'],[])
}
function pack() {
  perform(async()=>{
    const data=await post<{content:string;name:string}>('club/cards/export',{...storeForm(),members:props.members.map(m=>m.id)})
    const bytes=Uint8Array.from(atob(data.content),v=>v.charCodeAt(0))
    saveBlob(data.name,new Blob([bytes],{type:'application/octet-stream'}))
    notify('卡表已生成',data.name)
  },true)
}
async function decode(input:File):Promise<FilePayload> {
  if (csv.value) return {csv:new TextDecoder(encoding.value).decode(await input.arrayBuffer())}
  return new Promise((ok,reject)=>{
    const reader=new FileReader()
    reader.onerror=()=>reject(reader.error)
    reader.onload=()=>ok({content:String(reader.result).split(',')[1]})
    reader.readAsDataURL(input)
  })
}
function preview() {
  perform(async()=>{
    const data=await decode(file.value!)
    body.value=data
    report.value=await post<Report>('club/cards/preview',{...storeForm(),...data})
    state.value=''
    page.value=1
  },true)
}
async function commit() {
  batch.value=await post<Batch>('club/cards/import',{...storeForm(),...body.value,source:file.value!.name,mode:mode.value})
  report.value=file.value=body.value=undefined
  notify('已登记制卡批次',batch.value.id)
  emit('saved')
  change('log')
}
function show(item:Batch) {
  perform(async()=>batch.value=await get<Batch>(doc('club/cards/imports',item.id),storeQuery()),true)
}
function format(field:string,value:string|number) {
  return field==='balance'?money(Number(value),currency.value,true):value||'—'
}
function exportDetails(r:Batch) {
  saveSheet('制卡复核_'+r.id,['状态','会员编号','原行号','拒收原因'],[
    ...r.details.new.map(key=>['新增',key]),
    ...r.details.different.map(key=>['差异',key]),
    ...r.details.matched.map(key=>['一致',key]),
    ...r.details.errors.map(entry=>['拒收','',entry.position,entry.reason]),
  ])
}
</script>

<template>
  <Modal size="lg" title="卡表交换" :subtitle="shop.name+' · MC32'" :error="reason" :pending="working" @close="$emit('close')">
    <div class="stack">
      <nav class="tabs compact">
        <button :aria-pressed="tab==='read'" @click="change('read')">接收卡表</button>
        <button :aria-pressed="tab==='export'" @click="change('export')">制卡外发</button>
        <button :aria-pressed="tab==='log'" @click="change('log')">复核批次</button>
      </nav>
      <template v-if="tab==='read'">
        <div class="row-between wrap">
          <label class="file-picker">
            <Upload :size="17"/>
            <input type="file" accept=".dat,.csv" @change="choose" aria-label="选择卡表">
            <span>{{ file?.name||'选择 DAT 或 CSV 文件' }}</span>
          </label>
          <select aria-label="文件编码" v-if="csv" v-model="encoding" @change="report=undefined">
            <option value="utf-8">UTF-8</option>
            <option value="gbk">简体中文 GBK</option>
          </select>
          <button class="btn" v-if="file" :disabled="working" @click="preview">读取预览</button>
        </div>
        <div v-if="!report" class="stack">
          <div class="row-between">
            <span class="row-tight"><FileSpreadsheet :size="17"/>制卡清单</span>
            <button class="btn-link" @click="template"><Download :size="16"/>下载 CSV 模板</button>
          </div>
          <p class="gloss">支持 MC32 定长卡表，或按模板填写卡号、门店、姓名、手机、等级、积分、余额、生日与会员编号。CSV 余额列按元录入。</p>
        </div>
        <template v-else>
          <dl class="ribbon">
            <div><dt>已识别</dt><dd>{{ numeric(report.totals.count) }}</dd></div>
            <div><dt>新增会籍</dt><dd>{{ numeric(added) }}</dd></div>
            <div><dt>差异卡片</dt><dd>{{ numeric(different) }}</dd></div>
            <div><dt>积分合计</dt><dd>{{ numeric(report.totals.points) }}</dd></div>
            <div><dt>余额合计</dt><dd>{{ money(report.totals.cash,currency) }}</dd></div>
          </dl>
          <div class="stack-tight" v-if="report.errors.length||report.totals.duplicates.length">
            <p class="negative" v-for="r in report.errors" :key="r.position">第 {{ r.position }} 行拒收，{{ r.reason }}</p>
            <p class="warning" v-for="[a,b] in report.totals.duplicates" :key="b">第 {{ b }} 行和第 {{ a }} 行卡号相同</p>
          </div>
          <div class="row-between wrap">
            <select aria-label="预览筛选" v-model="state" @change="page=1">
              <option value="">全部卡片</option>
              <option v-for="(v,k) in progress" :key="k" :value="k">{{ v }}</option>
            </select>
            <label class="field-inline">同号卡片
              <select v-model="mode"><option value="new">仅复核差异</option><option value="contact">同步姓名、手机</option></select>
            </label>
          </div>
          <div class="grid-wrap line" v-if="count">
            <table class="grid-table">
              <thead><tr><th>行</th><th>卡号 / 姓名</th><th>等级</th><th class="num">积分</th><th class="num">余额</th><th>复核结果</th></tr></thead>
              <tbody><tr v-for="r in portion" :key="r.position">
                <td>{{ r.position }}</td><td>{{ r.number }}<span class="aux">{{ r.name }} · {{ r.phone }}</span></td>
                <td>{{ r.tier }}</td><td class="num">{{ numeric(r.points) }}</td><td class="num">{{ money(r.balance,currency) }}</td>
                <td>{{ progress[status(r)] }} {{ r.current_id }}
                  <span class="aux" v-for="(v,k) in r.diff" :key="k">{{ labels[k] }}　{{ format(k,v.account) }} → {{ format(k,v.card) }}</span>
                </td>
              </tr></tbody>
            </table>
          </div>
          <Pager v-model="page" v-model:size="size" :total="count" compact/>
        </template>
      </template>
      <template v-else-if="tab==='export'">
        <p v-if="!members.length" class="empty-state">请在会员中心勾选需要制卡的会籍。</p>
        <template v-else>
          <p>已选择 {{ members.length }} 位会员。优先使用有效的实体卡。</p>
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr><th>会员</th><th>手机号</th><th>等级</th><th class="num">积分</th><th class="num">余额</th></tr></thead>
              <tbody><tr v-for="r in members" :key="r.id">
                <td>{{ r.name }}<span class="aux">{{ r.id }}</span></td><td>{{ r.phone }}</td><td>{{ r.tier }}</td>
                <td class="num">{{ numeric(r.points) }}</td><td class="num">{{ money(r.balance,r.currency,true) }}</td>
              </tr></tbody>
            </table>
          </div>
        </template>
      </template>
      <div class="surface" v-else>
        <RecordSet :source="imports" compact label="暂无制卡复核记录" v-slot="{items}">
          <table class="grid-table">
            <thead><tr><th>批次</th><th>文件</th><th class="num">识别</th><th class="num">新增</th><th class="num">差异</th><th class="num">拒收</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="show(r)">
              <td><button class="btn-link mono">{{ r.id }}</button><span class="aux">{{ stamp(r.created_at) }}</span></td><td>{{ r.source }}</td>
              <td class="num">{{ r.entries }}</td><td class="num">{{ r.added }}</td><td class="num">{{ r.changed }}</td><td class="num">{{ r.rejected }}</td>
            </tr></tbody>
          </table>
        </RecordSet>
      </div>
    </div>
    <template #actions>
      <button class="btn" @click="$emit('close')" :disabled="working">关闭</button>
      <button v-if="tab==='export'" class="btn-primary" :disabled="working||!members.length" @click="pack">生成卡表</button>
      <button v-if="tab==='read'&&report" class="btn-primary" :disabled="working||!report.accepted.length" @click="confirm=true">接收卡表</button>
    </template>
  </Modal>
  <Ask v-if="confirm" title="登记制卡批次" submit="确认接收" :subtitle="file?.name" :operation="commit" @close="confirm=false">
    <p>新增 {{ added }} 个会员。{{ mode==='contact'?'同号卡片将以文件中的姓名和手机更新会籍。':'同号卡片仅登记差异。' }}</p>
    <p class="gloss">已有会员的积分、储值余额和等级保持原值。</p>
  </Ask>
  <Modal v-if="batch" title="制卡复核结果" :subtitle="batch.source" @close="batch=undefined">
    <div class="stack">
      <DocRef :code="batch.id" label="批次"/>
      <dl class="detail-grid">
        <div><dt>新增</dt><dd>{{ batch.added }} 位</dd></div>
        <div><dt>一致</dt><dd>{{ batch.matched }} 位</dd></div>
        <div><dt>差异</dt><dd>{{ batch.changed }} 位</dd></div>
        <div><dt>拒收</dt><dd>{{ batch.rejected }} 条</dd></div>
      </dl>
      <p class="negative" v-for="r in batch.details.errors" :key="r.position">第 {{ r.position }} 行　{{ r.reason }}</p>
    </div>
    <template #actions>
      <button class="btn" @click="batch=undefined">关闭</button>
      <button class="btn-primary" @click="exportDetails(batch)">导出复核明细</button>
    </template>
  </Modal>
</template>

<style scoped>
.file-picker {
  flex:1;
  display:flex;
  gap:8px;
  align-items:center;
  padding:14px;
  border:1px dashed var(--field);
  border-radius:8px;
  background:var(--light);
  position:relative;
  overflow:hidden;
}
.file-picker input { position:absolute; inset:0; cursor:pointer; opacity:0 }
.file-picker:focus-within { border-color:var(--focus) }
</style>
