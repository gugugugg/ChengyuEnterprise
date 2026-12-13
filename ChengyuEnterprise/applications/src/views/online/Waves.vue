<script setup lang="ts">
import { computed,ref } from 'vue'
import { ClipboardList,RefreshCw } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { type WaveSummary,type Wave,warehouseSite,batchStates,transports } from '@/core/waves'
import { depot,depotId,depotStore,stores } from '@/core/station'
import { qty,stamp } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import WaveDraft from './WaveDraft.vue'
import WavePanel from './WavePanel.vue'

const {read,consume}=useJump()
const sites=computed(()=>stores.value.filter(s=>s.warehouse_id===depotId.value))
const site=ref(depotStore.value.id)
const state=ref('')
const destination=ref('')
const owner=ref('')
const creating=ref(false)
const selected=ref(read('id'))
const feed=useList<WaveSummary>('picking/waves',()=>({
  ...warehouseSite(site.value),state:state.value,owner:owner.value,destination:destination.value,
}))
function saved(row:Wave) {
  creating.value=false
  state.value=destination.value=owner.value=feed.search.value=''
  feed.find()
  feed.refresh()
  selected.value=row.id
}
function close() {
  selected.value=''
  consume('id')
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>波次拣货</h1><p>{{ depot.name }}　·　库区领单、分货与交接</p></div>
      <div class="actions">
        <select v-model="site" aria-label="接单门店">
          <option v-for="s in sites" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
        <button class="btn-icon" aria-label="刷新" @click="feed.refresh"><RefreshCw :size="17"/></button>
        <button class="btn-primary" @click="creating=true"><ClipboardList :size="16"/>编排波次</button>
      </div>
    </header>
    <section class="surface">
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="波次号或名称" @submit="feed.find"/>
        <select v-model="state" aria-label="波次进度">
          <option value="">全部进度</option>
          <option v-for="(term,key) in batchStates" :key :value="key">{{ term[0] }}</option>
        </select>
        <select v-model="destination" aria-label="履约方式">
          <option value="">全部方式</option>
          <option v-for="(label,key) in transports" :key :value="key">{{ label }}</option>
        </select>
        <input v-model.trim="owner" placeholder="负责人">
      </div>
      <RecordSet :source="feed" v-slot="{items}" scroll label="本店暂无波次" hint="选择已收款线上订单，按批次和库区分派作业">
        <table class="grid-table">
          <thead><tr>
            <th>波次名称 / 编号</th><th>负责人</th><th>送达方式</th><th class="num">订单</th><th class="num">待拣数量</th>
            <th>建单 / 下发</th><th>进度</th><th class="stick">操作</th>
          </tr></thead>
          <tbody><tr v-for="w in items" :key="w.id" class="clickable" @click="selected=w.id">
            <td><strong class="main-item">{{ w.label }}</strong><DocRef :code="w.id"/></td><td>{{ w.owner }}</td>
            <td>{{ transports[w.destination] }}</td><td class="num">{{ w.orders }}</td><td class="num">{{ qty(w.pending) }}</td>
            <td>{{ stamp(w.created_at) }}<span class="aux">{{ stamp(w.released_at) }}</span></td>
            <td><StateTag :terms="batchStates" :value="w.state"/></td>
            <td class="stick fit"><button class="btn-link">作业单</button></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <WaveDraft v-if="creating" :store="site" @saved="saved" @close="creating=false"/>
    <WavePanel v-if="selected" :id="selected" :store="site" @close="close" @changed="feed.refresh"/>
  </main>
</template>
