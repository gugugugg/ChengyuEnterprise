<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { currency } from '@/core/station'
import { money, stamp } from '@/core/format'
import { inspections, measures, position, remarks, type Order, type Reading, type Survey } from '@/core/rail'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Transcribe from './Transcribe.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];change:[];open:[string]}>()
const path='rail/surveys/'+props.id
const {data:sheet,loading,error,refresh}=useRead<Survey>(path,current())
const {working,perform,reason}=useAction()
const checked=ref<number[]>([])
const selected=ref<Reading>()
const filter=ref('')
const find=ref('')
const memo=ref('')
const action=ref('')
const names:Record<string,string>={
  check:'回读未巡签位',refer:'转交楼面巡架',change:'开立修正单',resolve:'核实差异',close:'签回巡签单',
}
const detail:Record<string,string>={
  refer:'向楼面开出巡架记录，已转办的签位保留原单。',
  change:'按当前档案编制换签单。请到编版单完成复核与下发。',
  resolve:'已下发的修正单和转办的巡架记录同时办理核实，未写入的签位继续留单。',
  close:'已巡完所有签位，交回本次记录。',
}
function open(row:Reading){
  return ['open','referred','changed'].includes(row.phase)
}
const list=computed(()=>(sheet.value?.items||[]).filter(r=>{
  if(filter.value==='exceptions'&&!open(r))return false
  if(filter.value&&filter.value!=='exceptions'&&filter.value!==r.phase)return false
  return [r.address,r.sku,r.expected.title,r.barcode,r.observed?.sku,r.observed?.title]
    .join(' ').toLowerCase().includes(find.value.trim().toLowerCase())
}))
function transcribe(item:Reading){
  reason.value=''
  selected.value=item
}
function ask(kind:string){
  reason.value=''
  action.value=kind
  memo.value=''
}
function submit(type:string,fields?:object){
  perform(async()=>{
    const data=fields||{addresses:checked.value,memo:memo.value}
    const route=path+'/'+type
    if(type==='change'){
      const next=await issue<Order>(route,data)
      await refresh()
      notify('已开立修正单',next.id)
      emit('open',next.id)
    }else if(type==='refer'){
      const out=await issue<{survey:Survey;items:unknown[]}>(route,data)
      sheet.value=out.survey
      notify('楼面已收办',out.items.length+' 条巡架记录')
    }else{
      const out=await issue<Survey>(route,data)
      sheet.value=out
      notify(type==='check'?'已记录巡签':names[type]+'已办理','未巡 '+out.skipped+'　待核 '+out.differences)
    }
    selected.value=undefined
    action.value=''
    checked.value=[]
    emit('change')
  },true)
}
</script>

<template>
  <Modal :title="sheet?.purpose||'巡签单'" :subtitle="id" size="xl"
    :error="!selected&&!action?reason:''" @close="emit('close')">
    <AsyncState :loading="loading&&!sheet" :error="error" @retry="refresh">
      <div v-if="sheet" class="stack">
        <div class="actions">
          <h3>{{sheet.panel}} · {{sheet.business_day}}</h3>
          <StateTag :terms="inspections" :value="sheet.status"/>
          <span>{{sheet.operator}}　{{stamp(sheet.opened)}}</span>
          <span class="grow"/>
          <p>已巡 {{sheet.inspected}}　未巡 {{sheet.skipped}}　相符 {{sheet.matched}}　待核 {{sheet.differences}}</p>
        </div>
        <p v-if="sheet.notes">{{sheet.notes}}</p>
        <div class="actions">
          <input v-model="find" aria-label="查找签位" placeholder="签位、货号、品名或条码">
          <select v-model="filter" aria-label="巡签状态">
            <option value="">全部记录</option><option value="exceptions">待核差异</option>
            <option v-for="(count,k) in sheet.phases" :value="k" :key="k">{{inspections[k]?.[0]}} {{count}}</option>
          </select>
          <span class="grow"/>
          <button v-if="sheet.skipped" class="btn" :disabled="working" @click="submit('check',{machine:true})">回读未巡签位</button>
          <button class="btn" @click="refresh">重读</button>
        </div>
        <div class="surface grid-wrap walk">
          <table class="grid-table small">
            <thead><tr><th>签位</th><th>品名</th><th class="num">柜上折合</th><th class="num">应标</th>
              <th>实查</th><th>差异</th><th>办理进度</th><th/></tr></thead>
            <tbody><tr v-for="r in list" :key="r.address">
              <td><label class="row-tight">
                <input v-if="open(r)" type="checkbox" v-model="checked" :value="r.address">{{position(r.address)}}
              </label></td>
              <td>{{r.expected.title}}<p class="subtle">{{r.sku}} · {{r.source}}</p></td>
              <td class="num">{{money(r.listed.screen,currency)}}</td>
              <td class="num">{{money(r.expected.price,currency)}} / {{measures[r.expected.unit]}}
                <p v-if="r.expected.alternate" class="subtle">副栏 {{money(r.expected.alternate,currency)}}</p></td>
              <td>{{money(r.observed?.price,currency)}}
                <span v-if="r.observed?.unit"> / {{measures[r.observed.unit]}}</span>
                <p class="subtle">{{r.observed?.sku}}　{{r.observed?.title}}</p></td>
              <td><span :class="{warn:open(r)}">{{remarks(r.defects)||'—'}}</span>
                <p v-if="r.memo" class="subtle">{{r.memo}}</p></td>
              <td><StateTag :value="r.phase" :terms="inspections"/>
                <p v-if="r.reassigned" class="subtle">{{r.reassigned}}</p>
                <p v-if="r.remedy"><button class="btn-link" @click="emit('open',r.remedy)">{{r.remedy}}</button></p>
              </td>
              <td><button v-if="sheet.status==='open'" class="btn-link" @click="transcribe(r)">
                {{r.phase==='pending'?'抄签':'复点'}}
              </button></td>
            </tr></tbody>
          </table>
          <p v-if="!list.length" class="tools subtle">没有对应的签位记录。</p>
        </div>
        <p v-if="sheet.closed" class="subtle">签回　{{sheet.signer}}　{{stamp(sheet.closed)}}</p>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="sheet?.status==='open'">
        <template v-if="sheet.differences">
          <button class="btn" v-if="sheet.fixture" @click="ask('refer')">转楼面巡架</button>
          <button class="btn" @click="ask('change')">开修正单</button>
          <button class="btn" @click="ask('resolve')">核实差异</button>
          <span v-if="checked.length">已选 {{checked.length}} 条</span>
          <span class="subtle" v-else>办理全部待核记录</span>
        </template>
        <span class="grow"/>
        <button class="btn-primary" :disabled="!!sheet.skipped||!!sheet.differences" @click="ask('close')">签回巡签单</button>
      </template>
      <button v-else class="btn" @click="emit('close')">关闭</button>
    </template>
  </Modal>
  <Transcribe v-if="selected" :row="selected" :pending="working" :error="reason" @close="selected=undefined"
    @save="submit('check',$event)"/>
  <Modal v-if="action" :title="names[action]" :subtitle="id" submit="确认办理"
    :pending="working" :error="reason" @close="action=''" @submit="submit(action)">
    <div class="stack">
      <p>{{detail[action]}}</p>
      <p v-if="action!=='close'">办理范围　{{checked.length?checked.map(position).join('、'):'全部待核签位'}}</p>
      <label v-if="action!=='refer'" class="field"><span>办理意见</span>
        <textarea v-model.trim="memo" autofocus rows="2"/>
      </label>
    </div>
  </Modal>
</template>

<style scoped>
.walk { max-height:56vh;overflow:auto }
.warn { color:var(--copper-dark) }
</style>
