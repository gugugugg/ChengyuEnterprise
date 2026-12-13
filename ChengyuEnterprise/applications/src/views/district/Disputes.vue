<script setup lang="ts">
import { ref } from 'vue'
import { ArrowUpRight, ClipboardCheck, RefreshCw, UserRound } from 'lucide-vue-next'
import { books, current, bookName } from '@/core/district'
import { caseStates, type Case, type IndexRow } from '@/core/proof'
import { today, operator, shop } from '@/core/station'
import { stamp, numeric } from '@/core/format'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import CaseFile from './CaseFile.vue'

const jump=useJump()
const series=ref(jump.read('series'))
const selected=ref(jump.read('id'))
const department=ref('')
const responsible=ref('')
const category=ref('all')
const state=ref('')
const folders=useList<IndexRow>('balance',current(),{size:100})
const filters=current(()=>({
  department:department.value,series:series.value,state:state.value,
  responsible:category.value==='mine'?operator.value:responsible.value,
  late:category.value==='late'||undefined,
}))
const desk=useList<Case>('settlement-cases',filters,{size:20})
const choices=[['all','全部'],['mine','我经办的'],['late','已逾期']]
function late(row:Case) {
  return row.due_date && row.due_date<today.value && !['accepted','closed'].includes(row.state)
}
function close() {
  selected.value=''
  jump.consume('id')
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>差异转办</h1><p>{{shop.name}}　/　{{today}}　·　营业核对室</p></div>
      <div class="actions">
        <button class="btn" @click="desk.refresh"><RefreshCw :size="16" :class="{busy:desk.loading.value}" />刷新</button>
        <button class="btn-primary" @click="jump.move('/hq/balance',{id:series})">
          <ClipboardCheck :size="16"/>查阅底稿
        </button>
      </div>
    </header>
    <div class="surface">
      <div class="tabs">
        <button v-for="[code,title] of choices" :key="code" :aria-pressed="category===code" @click="category=code">
          <UserRound v-if="code==='mine'" :size="14" />{{title}}
          <span v-if="category===code" class="tally">{{numeric(desk.total.value)}}</span>
        </button>
      </div>
      <div class="tools">
        <SearchInput v-model="desk.search.value" placeholder="查询单号或事项" @submit="desk.find"/>
        <select v-model="series" aria-label="会核底稿">
          <option value="">所有底稿</option>
          <option v-for="row of folders.items.value" :key="row.id" :value="row.id">{{row.heading}} · {{row.id}}</option>
        </select>
        <select v-model="department" aria-label="业务分册">
          <option value="">全部业务册</option>
          <option v-for="b of books" :key="b.code" :value="b.code">{{b.name}}</option>
        </select>
        <select v-model="state" aria-label="办理状态">
          <option value="">全部状态</option>
          <option v-for="([name],key) in caseStates" :key="key" :value="key">{{name}}</option>
        </select>
        <input v-if="category!=='mine'" v-model.lazy.trim="responsible" aria-label="经办人" placeholder="经办人" class="agent">
      </div>
      <RecordSet :source="desk" label="没有找到差异单" hint="从底稿选择分办差异，或改动上面的条件。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr>
              <th>事项</th><th>分册</th><th>进度</th><th class="num">项数</th><th>经办</th><th>复核期限</th>
              <th>原次底稿</th><th>最近意见</th><th class="stick">办理</th>
            </tr></thead>
            <tbody>
              <tr v-for="row in items" :key="row.id">
                <td>
                  <button class="btn-link nowrap" @click="selected=row.id">{{row.title}}</button>
                  <span class="aux mono">{{row.id}}</span>
                </td>
                <td class="nowrap">{{bookName(row.department)}}</td><td><StateTag :value="row.state" :terms="caseStates"/></td>
                <td class="num">{{numeric(row.entries)}}</td>
                <td class="nowrap">{{row.responsible||'待定'}}<span class="aux">{{row.issuer}} 交办</span></td>
                <td class="nowrap" :class="{warning:late(row)}">{{row.due_date||'未定'}}
                  <span v-if="late(row)" class="aux warning">已逾期</span>
                </td>
                <td><button class="stub-number" @click="jump.move('/hq/balance',{id:row.series})">{{row.series}}</button>
                  <span class="aux nowrap">{{stamp(row.created_at)}}</span></td>
                <td><p class="remarks">{{row.reason||row.recommendation||'—'}}</p></td>
                <td class="stick">
                  <button class="btn btn-small" @click="selected=row.id">查看<ArrowUpRight :size="14" /></button>
                </td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <CaseFile v-if="selected" :code="selected" :key="selected" @open="id=>selected=id"
      @close="close" @changed="desk.refresh" />
  </section>
</template>

<style scoped>
.agent { width: 120px }
.remarks {
  min-width: 110px;
  max-width: 25em;
  color: var(--text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
