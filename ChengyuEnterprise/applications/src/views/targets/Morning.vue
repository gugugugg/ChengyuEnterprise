<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ClipboardList, FileSpreadsheet, RefreshCw } from 'lucide-vue-next'
import { current } from '@/core/district'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { stages, type Candidate,type Options,type Plan } from '@/core/targets'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Prepare from '../sheets/Prepare.vue'
import Period from './Period.vue'
import Board from './Board.vue'
import Tracking from './Tracking.vue'
import Reviews from './Reviews.vue'
import Comparison from './Comparison.vue'
import Tickets from './Tickets.vue'
import Briefing from './Briefing.vue'

const jump=useJump()
const id=ref(jump.read('id'))
const view=ref(jump.read('view','board'))
const branch=ref('')
const item=ref('')
const date=ref('')
const time=ref('')
const printing=ref(false)
const tracing=ref<{store:string;ref:string;day?:string}>()
const task=ref<{store:string;ref:string;metric:string}>()
const focus=ref('')
const serial=ref(0)
const {data:dictionary,error:lookupError,refresh:lookup}=useRead<Options>('targets/options',current())
const list=useRead<{items:Candidate[]}>('targets',current({limit:100}))
const {data:plan,loading,error,refresh}=useRead<Plan>(()=>'targets/'+id.value,current({limit:1}),()=>!!id.value)
const tabs={board:'达成概览',goals:'分项追踪',days:'逐日实绩',compare:'同店比较',reviews:'跟踪意见'}
const at=computed(()=>date.value+(time.value&&date.value?'T'+time.value:''))
const options=computed(()=>list.data.value?.items||[])
const viewing=computed(()=>['board','goals','days'].includes(view.value))
watch(options,rows=>{
  if(!id.value&&rows.length)id.value=(rows.find(r=>r.stage==='approved')||rows[0]).id
},{immediate:true})
watch(id,()=>{
  item.value=''
  branch.value=''
  focus.value=''
})
function update(){
  lookup()
  list.refresh()
  refresh()
  serial.value++
}
function select(store:string,ref:string){
  branch.value=store
  item.value=ref
  view.value='goals'
}
function recorded(key:string){
  task.value=undefined
  focus.value=key
  view.value='reviews'
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>经营晨会</h1><p>营业计划　/　核对实绩、安排跟进与确认结果</p></div>
      <div class="actions">
        <button class="btn" @click="update"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="jump.move('/hq/targets',{id})"><ClipboardList :size="16"/>营业目标</button>
        <button class="btn-primary" :disabled="!plan" @click="printing=true"><FileSpreadsheet :size="16"/>编报实绩表</button>
      </div>
    </header>
    <div class="surface">
      <div class="tools">
        <label class="field-inline">计划
          <select v-model="id" class="plan-name">
            <option value="" disabled>选择营业计划</option>
            <option v-if="plan&&!options.some(r=>r.id===id)" :value="id">{{plan.name}} · 第 {{plan.version}} 版</option>
            <option v-for="r in options" :key="r.id" :value="r.id">{{r.name}} · 第 {{r.version}} 版 · {{stages[r.stage]?.[0]}}</option>
          </select>
        </label>
        <template v-if="plan">
          <StateTag :value="plan.stage" :terms="stages"/>
          <span class="subtle">{{plan.starts}} 至 {{plan.ends}} · {{plan.currency}}</span>
        </template>
      </div>
      <nav class="tabs">
        <button v-for="(text,k) in tabs" :key="k" :aria-pressed="view===k" @click="view=k">{{text}}</button>
      </nav>
      <div v-if="plan&&view!=='compare'" class="tools">
        <Period v-model:branch="branch" v-model:item="item" :branches="plan.branches" :lines="plan.terms.items"
          :starts="plan.starts" :ends="plan.ends"/>
        <template v-if="viewing">
          <label class="field-inline">截至<input type="date" v-model="date"></label>
          <input type="time" aria-label="截止时刻" :disabled="!date" v-model="time">
          <button v-if="date" class="btn-link" @click="date='';time=''">回到现在</button>
          <small class="subtle">{{date?(time?'按所选时刻':'按当日结束'):'当前营业时刻'}}</small>
        </template>
      </div>
    </div>
    <AsyncState :loading="loading||list.loading.value" :error="error||list.error.value||lookupError"
      :empty="!id" label="还没有营业计划" hint="请在营业目标中拟定计划。" @retry="update">
      <template v-if="plan&&dictionary">
        <Board v-if="view==='board'" :key="serial" :plan :dictionary :branch :item :at @inspect="select"/>
        <Tracking v-if="view==='goals'||view==='days'" :key="view+serial" :daily="view==='days'"
          :plan :dictionary :branch :item :at @tickets="tracing=$event" @assign="task=$event"/>
        <Reviews v-if="view==='reviews'" :key="serial" :branch :item :plan :focus @seen="focus=''"/>
        <Comparison v-if="view==='compare'" :key="serial" :plan :dictionary/>
        <Tickets v-if="tracing" :plan :at :request="tracing" :dictionary @close="tracing=undefined"/>
        <Briefing v-if="task" :plan :task :dictionary @close="task=undefined" @saved="recorded"/>
        <Prepare v-if="printing" :source="{template:'plan'}" title="营业目标执行表"
          :initial="{target:plan.id,from:plan.starts,to:plan.ends}" @close="printing=false"
          @saved="jump.move('/hq/books',{id:$event})"/>
      </template>
    </AsyncState>
  </section>
</template>

<style scoped>
.plan-name { max-width: min(70vw,27rem) }
</style>
