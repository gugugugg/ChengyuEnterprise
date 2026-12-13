<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { current,issue,shortName } from '@/core/district'
import { useRead } from '@/core/lists'
import { notify,useAction } from '@/core/notices'
import { stamp } from '@/core/format'
import { reportNumber } from '@/core/reports'
import { replies,type Plan,type Response } from '@/core/targets'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{id:string;plan:Plan}>()
const emit=defineEmits<{close:[];changed:[]}>()
const path='targets/reviews/'+props.id
const {data,loading,error,refresh}=useRead<Response>(path,current())
const {working,perform,reason}=useAction()
const comment=ref('')
const lines=ref<{index:number;checked:boolean;result:string}[]>([])
const closed=computed(()=>data.value?.state==='closed')
const labels:Record<string,string>={planned:'全期计划',applied:'应完',posted:'实绩',delta:'进度差'}
watch(data,r=>{
  if(!r)return
  comment.value=r.response||''
  lines.value=r.actions.map((a,i)=>({index:i+1,result:a.result||'',checked:a.checked}))
})
const changed=computed(()=>lines.value.filter((r,i)=>{
  const before=data.value!.actions[i]
  return before.checked!==r.checked||(before.result||'')!==r.result
}))
function figure(n:number|null){
  return reportNumber(n,data.value!.current.metric,props.plan.currency)
}
function save(end=false){
  perform(async()=>{
    data.value=await issue<Response>(path+(end?'/close':'/report'),end?{}:{comment:comment.value,lines:changed.value})
    notify(end?'跟踪意见已结案':'执行情况已签回',props.id)
    emit('changed')
  },true)
}
</script>

<template>
  <Modal title="跟踪意见签回" size="lg" :subtitle="id" :error="reason" :pending="working"
    :submit="closed?undefined:'保存签回'" @submit="save()" @close="emit('close')">
    <template #leading v-if="data?.state==='answered'">
      <button class="btn" type="button" :disabled="working||!!changed.length||comment!==(data.response||'')" @click="save(true)">确认结案</button>
    </template>
    <AsyncState :loading :error @retry="refresh">
      <section v-if="data" class="stack">
        <div class="actions">
          <StateTag :value="data.state" :terms="replies"/>
          <h3>{{shortName(data.store)}} · {{data.item}}</h3>
          <span class="grow subtle">{{data.type}} · {{data.owner}}</span>
          <b v-if="data.late" class="loss">逾期</b> 截止 {{data.due}}
        </div>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>进度复查</th><th class="num">登记时 · {{stamp(data.created)}}</th>
              <th class="num">当前</th><th class="num">变动</th></tr></thead>
            <tbody><tr v-for="(p,k) in data.change" :key="k">
              <td>{{labels[k]}}</td><td class="num">{{figure(p.previous)}}</td>
              <td class="num">{{figure(p.current)}}</td><td class="num">{{figure(p.variance)}}</td>
            </tr></tbody>
          </table>
        </div>
        <div v-for="(r,i) in lines" :key="r.index" class="surface pad stack">
          <div class="actions">
            <strong>{{r.index}}　{{data.actions[i].task}}</strong>
            <span class="grow subtle">{{data.actions[i].assignee}}　{{data.actions[i].due}}</span>
            <label class="row-tight"><input type="checkbox" :disabled="closed" v-model="r.checked">完成</label>
          </div>
          <p v-if="data.actions[i].goal!=null" class="subtle">预期值 {{figure(data.actions[i].goal)}}</p>
          <p v-if="data.actions[i].note">{{data.actions[i].note}}</p>
          <label class="field">
            <span>执行结果 {{i+1}}</span>
            <input v-model.trim="r.result" :readonly="closed" :required="r.checked" placeholder="记录已完成的工作或待协调事项">
          </label>
          <p class="subtle" v-if="data.actions[i].updated">{{data.actions[i].by}} · {{stamp(data.actions[i].updated)}}</p>
        </div>
        <label class="field"><span>门店答复</span><textarea rows="2" v-model.trim="comment" :readonly="closed"/></label>
      </section>
    </AsyncState>
  </Modal>
</template>
