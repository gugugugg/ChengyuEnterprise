<script setup lang="ts">
import { ref } from 'vue'
import { Plus, RefreshCw } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { depot } from '@/core/station'
import { numeric, ratio, stamp } from '@/core/format'
import DocRef from '@/shared/DocRef.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import { depotQuery } from './stock'
import { type CycleRow, cycleTypes, cycleStates } from './cycle'
import NewCycle from './NewCycle.vue'
import CycleBook from './CycleBook.vue'

const {read,consume} = useJump()
const state = ref(read('status'))
const selected = ref(read('id'))
const creating = ref(Boolean(read('new')))
const feed = useList<CycleRow>('cycles', () => ({...depotQuery(),status:state.value}))
function close() {
  creating.value = false
  selected.value = ''
  if (read('new') || read('id')) consume('new','id')
}
function created(id:string) {
  creating.value = false
  selected.value = id
  feed.refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>库存盘点</h1><p>{{ depot.name }}　·　初盘、复核与差异过账</p></div>
      <div class="actions">
        <button class="btn" @click="feed.refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn-primary" @click="creating=true"><Plus :size="17"/>发起盘点</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!state" @click="state=''">全部盘点单</button>
        <button v-for="([title],key) in cycleStates" :key="key" :aria-pressed="state===key" @click="state=String(key)">{{ title }}</button>
      </div>
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="盘点单号、标题或发起人" @submit="feed.find"/>
        <span class="subtle push body-small">盘点期间卖场可继续营业</span>
      </div>
      <RecordSet :source="feed" v-slot="{items}" scroll label="尚无符合条件的盘点单" hint="发起盘点时可圈定货位、品类或指定商品">
        <table class="grid-table">
          <thead>
            <tr><th>标题 / 单号</th><th>类型</th><th>进度</th><th>状态</th><th>发起人</th><th>开始时间</th><th>结束时间</th><th class="stick">操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.id">
              <td><div class="main-item">{{ r.title }}</div><span class="aux"><DocRef :code="r.id"/></span></td>
              <td class="nowrap">{{ cycleTypes[r.kind] || r.kind }}</td>
              <td>
                <div class="progress"><i :style="{width:ratio(r.completed,r.line_count)+'%'}"/></div>
                <span class="aux">{{ numeric(r.completed) }} / {{ numeric(r.line_count) }}</span>
              </td>
              <td><StateTag :value="r.status" :terms="cycleStates"/></td>
              <td class="nowrap">{{ r.operator }}</td>
              <td class="timestamp">{{ stamp(r.opened_at) }}</td>
              <td class="timestamp">{{ stamp(r.closed_at) }}</td>
              <td class="stick fit"><button class="btn-link">{{ r.closed_at?'查看':'登记盘点' }}</button></td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <NewCycle v-if="creating" @created="created" @close="close"/>
    <CycleBook v-if="selected" :id="selected" @changed="feed.refresh" @close="close"/>
  </main>
</template>

<style scoped>
.progress { width: 100px; height: 6px; border-radius: 3px; overflow: hidden; background: var(--rule); margin-bottom: 5px }
.progress i { display: block; height: 100%; background: var(--sea) }
</style>
