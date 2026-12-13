<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { current, issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { useAction } from '@/core/notices'
import { type Draft,type Publication,type Proof,type Comparison,formatCell,type Scalar } from '@/core/workbooks'
import Modal from '@/shared/Modal.vue'
import Pager from '@/shared/Pager.vue'

const props=defineProps<{draft:Publication;proof:Proof}>()
defineEmits<{close:[]}>()
const {perform,working,reason}=useAction()
const {data:others}=useRead<{items:Draft[]}>('forms/issues',current({
  template:props.draft.template,definition:props.draft.definition,limit:100,
}))
const left=ref(props.draft.based_on||'')
const selected=ref(0)
const sheet=computed(()=>props.proof.sheets[selected.value])
const keys=ref<string[]>([])
const compare=shallowRef<Comparison>()
const page=ref(1)
const size=ref(20)
const changes=computed(()=>compare.value?.sheets[0])
const lines=computed(()=>changes.value?.changes.slice((page.value-1)*size.value,page.value*size.value))
const kinds:Record<string,string>={new:'新增',removed:'移除',amended:'调整',unchanged:'一致'}
function show(key:string,value:Scalar|undefined) {
  if(value==null)return '—'
  const c=sheet.value.columns.find(c=>c.key===key)
  return c?formatCell(value,c,sheet.value.currency):String(value)
}
function calculate(){
  perform(async()=>{
    compare.value=await issue<Comparison>('forms/issues/compare',{
      before:left.value,after:props.draft.id,sheet:sheet.value.code,keys:keys.value,
    })
    page.value=1
  },true)
}
watch(sheet,s=>{keys.value=s.columns.slice(0,1).map(c=>c.key)},{immediate:true})
watch([keys,sheet,left],()=>{compare.value=undefined})
</script>

<template>
  <Modal size="xl" title="校对两份定稿" :subtitle="'本期 '+draft.id+'　'+draft.title" :error="reason"
    :pending="working" @close="$emit('close')">
    <div class="stack">
      <div class="actions">
        <label class="field-inline">前期定稿
          <input list="earlier-issues" v-model.trim="left" placeholder="输入或选择单号">
          <datalist id="earlier-issues">
            <option v-for="r in others?.items.filter(x=>x.id!==draft.id)" :key="r.id" :value="r.id">
              {{r.period_from}} 至 {{r.period_to}} · {{r.prepared}}
            </option>
          </datalist>
        </label>
        <label class="field-inline">对照表
          <select v-model="selected"><option v-for="(s,i) in proof.sheets" :key="s.code" :value="i">{{s.name}}</option></select>
        </label>
        <button class="btn-primary" :disabled="!left||!keys.length||working" @click="calculate">计算差异</button>
      </div>
      <div class="actions">
        <span>按以下栏匹配行</span>
        <label v-for="c in sheet.columns" :key="c.key" class="row-tight">
          <input type="checkbox" v-model="keys" :value="c.key">{{c.label}}
        </label>
      </div>
      <template v-if="changes">
        <div class="paper-band">
          <div v-for="(label,k) in kinds" :key="k"><dt>{{label}}</dt><dd>{{changes.counts[k]||0}} <span>行</span></dd></div>
        </div>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>归属</th><th>业务项</th><th>栏目</th><th class="num">前期</th>
              <th class="num">本期</th><th class="num">变动</th></tr></thead>
            <tbody>
              <tr v-for="t in changes.totals" :key="t.key">
                <td>汇总</td><td>{{changes.name}}</td><td>{{changes.headings[t.key]}}</td>
                <td class="num">{{show(t.key,t.before)}}</td><td class="num">{{show(t.key,t.after)}}</td>
                <td class="num"><b>{{show(t.key,t.delta)}}</b></td>
              </tr>
              <template v-for="(row,i) in lines" :key="i">
                <tr v-for="(t,j) in row.cells" :key="t.key">
                  <td v-if="!j" :rowspan="row.cells.length">{{kinds[row.kind]}}</td>
                  <td v-if="!j" :rowspan="row.cells.length">{{Object.values(row.keys).join(' / ')}}</td>
                  <td>{{changes.headings[t.key]}}</td><td class="num">{{show(t.key,t.before)}}</td>
                  <td class="num">{{show(t.key,t.after)}}</td><td class="num">{{show(t.key,t.delta)}}</td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        <Pager compact v-model="page" v-model:size="size" :total="changes.changes.length" unit="条变动"/>
      </template>
    </div>
  </Modal>
</template>
