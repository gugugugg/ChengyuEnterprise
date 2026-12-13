<script setup lang="ts">
import { ref } from 'vue'
import { workQuery,workPost,useWork,downloadReport,type JobDocument,type Published } from '@/core/work'
import { useList } from '@/core/lists'
import { doc } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import { stamp,numeric } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DocRef from '@/shared/DocRef.vue'
import Ask from '@/shared/Ask.vue'

const {job,document,types}=useWork()
const history=ref(false)
const kind=ref('')
const selected=ref<JobDocument>()
const shelf=useList<Published>('work/shelf',()=>({...workQuery(),kind:kind.value}),{enabled:()=>!history.value})
const archive=useList<JobDocument>('work/documents',()=>({...workQuery(),kind:kind.value}),{enabled:history})
const {perform,working}=useAction()
function versions(r:Published) {
  kind.value=r.kind
  archive.search.value=r.name
  archive.find()
  history.value=true
}
async function publish() {
  const next=await workPost<JobDocument>(doc('work/documents',selected.value!.id,'publish'))
  notify('报表柜已更新',next.name+' · 第 '+next.version+' 版')
  history.value=false
}
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="!history" @click="history=false">当前发布</button>
      <button :aria-pressed="history" @click="history=true">全部文件</button>
    </div>
    <SearchInput v-if="history" v-model="archive.search.value" placeholder="文件名、编号或备注" @submit="archive.find"/>
    <select aria-label="文件来源" v-model="kind">
      <option value="">全部来源</option><option v-for="t in types?.filter(t=>t.document)" :key="t.kind" :value="t.kind">{{ t.title }}</option>
    </select>
  </div>
  <RecordSet v-if="!history" :source="shelf" v-slot="{items}" label="报表柜尚未发布文件">
    <table class="grid-table">
      <thead><tr><th>文件名</th><th>版本</th><th>来源任务</th><th>发布人</th><th>发布时间</th><th class="num">记录</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.document">
        <td><button class="btn-link" @click="document(r.document)">{{ r.name }}</button><span class="aux mono">{{ r.document }}</span></td>
        <td>第 {{ r.version }} 版</td><td><DocRef :code="r.source" link @open="job(r.source)"/></td>
        <td>{{ r.publisher }}</td><td>{{ stamp(r.changed) }}</td><td class="num">{{ numeric(r.rows) }}</td>
        <td><div class="row-buttons">
          <button class="btn-link" :disabled="working" @click="perform(()=>downloadReport(r.document))">下载</button>
          <button class="btn-link" @click="versions(r)">历史版本</button>
        </div></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else :source="archive" v-slot="{items}" label="暂无任务文件">
    <table class="grid-table">
      <thead><tr><th>文件名 / 编号</th><th>版本</th><th>类型</th><th>制单人</th><th>创建时间</th><th class="num">行数</th><th class="num">字节数</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><button class="btn-link" @click="document(r.id)">{{ r.name }}</button><span class="aux mono">{{ r.id }}</span></td>
        <td>第 {{ r.version }} 版</td><td>{{ r.format.toUpperCase() }}</td><td>{{ r.creator }}</td>
        <td>{{ stamp(r.created_at) }}</td><td class="num">{{ numeric(r.rows) }}</td><td class="num">{{ numeric(r.bytes) }}</td>
        <td><div class="row-buttons">
          <button class="btn-link" :disabled="working" @click="perform(()=>downloadReport(r.id))">下载</button>
          <button class="btn-link" @click="selected=r">发布</button>
        </div></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Ask v-if="selected" title="发布报表" :subtitle="selected.name" submit="确认发布" :operation="publish" @close="selected=undefined">
    <p>将第 {{ selected.version }} 版作为同名报表的当前发布版本。其他版本仍可通过全部文件查看。</p>
  </Ask>
</template>
