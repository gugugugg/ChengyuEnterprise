<script setup lang="ts">
import { ref } from 'vue'
import { workQuery,workPost,useWork,jobStates,type Review,type Notice,type Published } from '@/core/work'
import { useList } from '@/core/lists'
import { doc,get,type Page } from '@/core/rpc'
import { stamp,numeric } from '@/core/format'
import { useAction } from '@/core/notices'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'

const {job,review,document}=useWork()
const mail=ref(false)
const state=ref('waiting')
const filter=ref('')
const desk=ref('')
const selected=ref<Review>()
const reviews=useList<Review>('work/reviews',()=>({...workQuery(),status:state.value}),{enabled:()=>!mail.value})
const alerts=useList<Notice>('work/mail',()=>({...workQuery(),desk:desk.value.trim(),state:filter.value}),{enabled:mail})
const {working,perform}=useAction()
function read(r:Notice) {
  perform(async()=>{
    await workPost(doc('work/mail',String(r.seq),'read'))
    alerts.refresh()
  })
}
function attachment(r:Notice) {
  perform(async()=>{
    const latest=await get<Page<Published>>('work/shelf',{...workQuery(),kind:r.kind,limit:1})
    document(latest.items[0]?.document||r.body.document_id!)
  })
}
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="!mail" @click="mail=false">主管复核</button>
      <button :aria-pressed="mail" @click="mail=true">完成通知</button>
    </div>
    <template v-if="mail">
      <input v-model="desk" type="search" placeholder="接收岗位或收件人">
      <select v-model="filter" aria-label="阅读状态"><option value="">全部通知</option><option value="new">未读</option><option value="read">已读</option></select>
    </template>
    <select v-else v-model="state" aria-label="复核状态">
      <option value="">全部记录</option><option value="waiting">待复核</option>
      <option value="handled">已处理</option><option value="cancelled">已撤销</option>
    </select>
  </div>
  <RecordSet v-if="!mail" :source="reviews" v-slot="{items}" label="当前没有待查看的复核单">
    <table class="grid-table">
      <thead><tr><th>复核单 / 任务</th><th>任务编号</th><th>签发时间</th><th class="num">数量</th><th>状态</th><th>处理人</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td>{{ r.title }}<span class="aux mono">{{ r.id }}</span></td><td><DocRef :code="r.task" link @open="job(r.task)"/></td>
        <td>{{ stamp(r.issued) }}</td><td class="num">{{ numeric(r.summary.count) }}</td>
        <td><StateTag :value="r.status" :terms="jobStates"/></td><td>{{ r.actor||'—' }}</td>
        <td><button class="btn-link" v-if="r.status==='waiting'" @click="review(r.task)">复核</button>
          <button v-else class="btn-link" @click="selected=r">记录</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else :source="alerts" v-slot="{items}" label="暂无任务通知" hint="创建任务时可填写回执接收岗位">
    <table class="grid-table">
      <thead><tr><th>通知 / 任务编号</th><th>接收岗位</th><th>订阅人</th><th>发出时间</th><th>结果</th><th>状态</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.seq">
        <td><div>{{ r.body.title }}</div><DocRef :code="r.task" link @open="job(r.task)"/></td>
        <td>{{ r.desk }}</td><td>{{ r.owner }}</td><td>{{ stamp(r.emitted) }}</td>
        <td><StateTag :value="r.body.status" :terms="jobStates"/><span v-if="r.body.error" class="aux">{{ r.body.error }}</span></td>
        <td><StateTag :value="r.state" :terms="jobStates"/></td>
        <td><div class="row-buttons">
          <button class="btn-link" v-if="r.body.document_id" :disabled="working" @click="attachment(r)">查看附件</button>
          <button class="btn-link" v-if="r.state==='new'" :disabled="working" @click="read(r)">标为已读</button>
        </div></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="selected" title="复核记录" :subtitle="selected.id" @close="selected=undefined">
    <dl class="detail-grid">
      <div><dt>复核人</dt><dd>{{ selected.actor||'—' }}</dd></div>
      <div><dt>处理时刻</dt><dd>{{ stamp(selected.handled) }}</dd></div>
      <div><dt>决定</dt><dd>{{ selected.decision==='approve'?'已通过':selected.decision==='reject'?'已退回':'已撤销' }}</dd></div>
      <div><dt>意见</dt><dd>{{ selected.memo||'—' }}</dd></div>
    </dl>
  </Modal>
</template>
