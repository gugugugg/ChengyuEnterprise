<script setup lang="ts">
import { ref } from 'vue'
import { useList } from '@/core/lists'
import { current } from '@/core/district'
import { stamp } from '@/core/format'
import { reviewStage,type Evaluation } from '@/core/merchandise'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import ReviewSheet from './ReviewSheet.vue'

const props=defineProps<{initial:string}>()
defineEmits<{seen:[]}>()
const id=ref(props.initial)
const state=ref('')
const list=useList<Evaluation>('range/reviews',current(()=>({state:state.value})))
</script>

<template>
  <div class="tools">
    <select v-model="state" aria-label="办理情况">
      <option value="">全部情况</option>
      <option v-for="([text],k) in reviewStage" :key="k" :value="k">{{text}}</option>
    </select>
    <button class="btn" @click="list.refresh">查询</button>
  </div>
  <RecordSet :source="list" label="尚无月评单" hint="从单品评估选择商品，提请评审。">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr><th>月评主题</th><th>观察期</th><th>提报人</th><th>签批</th><th>下达执行</th><th>办理情况</th><th>操作</th></tr></thead>
        <tbody><tr v-for="r in items" :key="r.id">
          <td><button class="btn-link" @click="id=r.id">{{r.title}}</button><p class="subtle">{{r.id}}</p></td>
          <td>{{r.starts}} 至 {{r.ends}}</td><td>{{r.author}}<p class="subtle">{{stamp(r.created)}}</p></td>
          <td>{{r.approver||'—'}}<p class="subtle">{{stamp(r.confirmed)}}</p></td>
          <td>{{stamp(r.executed)}}</td><td><StateTag :terms="reviewStage" :value="r.state"/></td>
          <td><button class="btn btn-small" @click="id=r.id">{{r.state==='issued'?'查看签收':'办理'}}</button></td>
        </tr></tbody>
      </table>
    </template>
  </RecordSet>
  <ReviewSheet v-if="id" :id @close="id='';$emit('seen')" @changed="list.refresh"/>
</template>
