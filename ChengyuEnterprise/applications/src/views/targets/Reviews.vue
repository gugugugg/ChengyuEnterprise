<script setup lang="ts">
import { ref } from 'vue'
import { current,shortName } from '@/core/district'
import { useList } from '@/core/lists'
import { today } from '@/core/station'
import { stamp,percent } from '@/core/format'
import { replies,type Plan,type Coaching } from '@/core/targets'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Reply from './Reply.vue'

const props=defineProps<{plan:Plan;branch:string;item:string;focus:string}>()
const emit=defineEmits<{seen:[]}>()
const state=ref('')
const owner=ref('')
const id=ref(props.focus)
const list=useList<Coaching>('targets/'+props.plan.id+'/reviews',current(()=>({
  branch:props.branch,ref:props.item,state:state.value,owner:owner.value,
})))
function close(){
  id.value=''
  emit('seen')
}
</script>

<template>
  <div class="surface">
    <div class="tools">
      <select v-model="state" aria-label="签回状态">
        <option value="">全部意见</option>
        <option v-for="([label],k) in replies" :key="k" :value="k">{{label}}</option>
      </select>
      <label class="field-inline">负责人<input v-model.trim.lazy="owner" placeholder="姓名"></label>
      <button class="btn" @click="list.refresh">查询</button>
    </div>
    <RecordSet :source="list" label="暂无跟踪意见" hint="对已下达的计划，可在分项追踪中选择门店登记意见。">
      <template #default="{items}">
        <table class="grid-table">
          <thead><tr>
            <th>跟踪号</th><th>门店</th><th>事项</th><th>负责人员</th><th>截止日</th>
            <th class="num">登记时达成率</th><th class="num">已完成</th><th>状态</th><th>操作</th>
          </tr></thead>
          <tbody><tr v-for="r in items" :key="r.id">
            <td><button class="btn-link" @click="id=r.id">{{r.id}}</button><p class="subtle">{{stamp(r.created)}}</p></td>
            <td>{{shortName(r.store)}}<p class="subtle">{{r.department||'全店'}}</p></td>
            <td>{{r.type}} · {{r.item}}</td><td>{{r.owner}}</td>
            <td>{{r.due}}<b v-if="r.due<today&&r.state!=='closed'" class="loss">　逾期</b></td>
            <td class="num">{{percent(r.summary.pace_bp)}}</td>
            <td class="num">{{r.actions.filter(a=>a.checked).length}} / {{r.actions.length}}</td>
            <td><StateTag :value="r.state" :terms="replies"/></td>
            <td><button class="btn btn-small" @click="id=r.id">{{r.state==='open'?'签回':r.state==='answered'?'复核':'查看'}}</button></td>
          </tr></tbody>
        </table>
      </template>
    </RecordSet>
    <Reply v-if="id" :id :plan @close="close" @changed="list.refresh"/>
  </div>
</template>
