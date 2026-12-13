<script setup lang="ts">
import { ref } from 'vue'
import { useList,useRead } from '@/core/lists'
import { type Service,type Workload,claims,serviceState,encounter } from '@/core/trade'
import { storeQuery } from '@/core/catalog'
import { stamp } from '@/core/format'
import { operator } from '@/core/station'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'

defineEmits<{open:[id:string];ticket:[id:string]}>()
const kind=ref('')
const state=ref('')
const late=ref(false)
const selected=ref('')
const show=ref(false)
const feed=useList<Service>('cases',()=>({
  ...storeQuery(),kind:kind.value,status:state.value,overdue:late.value||undefined,assigned:selected.value,
}))
const {data:load,refresh}=useRead<Workload>('service/aging',storeQuery)
defineExpose({refresh:()=>{feed.refresh();refresh()}})
function filter(key:string,owner:string) {
  state.value=feed.search.value=''
  late.value=show.value=false
  kind.value=key
  selected.value=owner||''
  feed.find()
}
</script>

<template>
  <div class="tools">
    <SearchInput v-model="feed.search.value" placeholder="单号、顾客姓名或联系方式" @submit="feed.find"/>
    <select v-model="kind" aria-label="服务类型"><option value="">全部类型</option>
      <option v-for="(name,key) in claims" :value="key" :key="key">{{ name }}</option>
    </select>
    <select v-model="state" aria-label="服务进度"><option value="">全部进度</option>
      <option v-for="([name],key) in serviceState" :key="key" :value="key">{{ name }}</option>
    </select>
    <label class="option"><input type="checkbox" v-model="late">仅超期</label>
    <button class="btn push" v-if="load" @click="show=true">待处理 {{ load.total }}　超期 {{ load.overdue }}</button>
  </div>
  <div class="tools compact">
    <label class="field-inline">处理人<input v-model.trim="selected" placeholder="姓名"></label>
    <button class="btn-link" @click="selected=operator">分派给我</button>
    <button class="btn-link" @click="filter('','')">清除</button>
  </div>
  <RecordSet :source="feed" scroll label="暂无符合条件的售后工单" v-slot="{items}">
    <table class="grid-table">
      <thead><tr><th>工单 / 登记时间</th><th>顾客</th><th>服务类型</th><th>原小票</th><th>处理人</th><th>办理时限</th><th>进度</th><th class="stick">操作</th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="$emit('open',r.id)">
        <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
        <td class="nowrap">{{ r.customer }}<span class="aux">{{ r.contact }}</span></td>
        <td class="nowrap">{{ claims[r.kind] }}<span class="aux">{{ encounter[r.source] }}</span></td>
        <td><button v-if="r.order_id" class="btn-link mono" @click.stop="$emit('ticket',r.order_id)">{{ r.order_id }}</button><span v-else>—</span></td>
        <td>{{ r.assigned||'—' }}</td>
        <td class="timestamp">{{ stamp(r.due_at) }}</td>
        <td><StateTag :terms="serviceState" :value="r.status"/></td>
        <td class="stick fit"><button class="btn-link">跟进</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="show&&load" title="未办结工单" :subtitle="'待处理 '+load.total+' 单'" @close="show=false">
    <div class="grid-wrap line" v-if="load.workload.length">
      <table class="grid-table">
        <thead><tr><th>类型</th><th>处理人</th><th class="num">待办</th><th class="num">等回复</th><th class="num">超期</th></tr></thead>
        <tbody><tr v-for="(r,i) in load.workload" :key="i">
          <td><button class="btn-link" @click="filter(r.kind,r.assigned)">{{ claims[r.kind] }}</button></td>
          <td>{{ r.assigned||'未分派' }}</td><td class="num">{{ r.total }}</td>
          <td class="num">{{ r.waiting }}</td><td class="num" :class="{negative:r.over}">{{ r.over }}</td>
        </tr></tbody>
      </table>
    </div>
    <p class="gloss" v-else>没有待处理工单。</p>
  </Modal>
</template>
