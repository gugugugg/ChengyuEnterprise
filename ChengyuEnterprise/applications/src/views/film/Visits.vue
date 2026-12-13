<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowLeftRight, LibraryBig, RefreshCw, ScanSearch } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { online, shop, storeShort, today, workstation } from '@/core/station'
import { usage, type Borrower, type Loan } from '@/core/film'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { notify, useAction } from '@/core/notices'
import { stamp } from '@/core/format'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'
import CatalogueSearch from './CatalogueSearch.vue'
import LoanDrawer from './LoanDrawer.vue'
import Registration from './Registration.vue'

interface Waiting {
  id:string
  branch:string
  reader:string
  status:string
  store_id:string
  volume:string
  pending_since:string
  note:string
}
const jump=useJump()
const counter=computed(()=>workstation.role==='pos')
const tab=ref(jump.read('tab','local'))
const scope=ref(jump.read('desk'))
const refno=ref(jump.read('ref'))
const volume=ref(jump.read('volume'))
const selected=ref(jump.read('id'))
const state=ref('')
const overdue=ref(false)
const folder=ref('')
const catalogue=ref<InstanceType<typeof CatalogueSearch>>()
const {reason,working,perform}=useAction()
const list=useList<Borrower>('film-readers',current(()=>({
  desk:scope.value,status:state.value,reference:refno.value,volume:volume.value,overdue:overdue.value?1:undefined,
})),{enabled:()=>tab.value==='local'})
const pending=useRead<{items:Waiting[]}>('film-delivery',current())
function update() {
  if(tab.value==='lookup')catalogue.value?.reload()
  if(tab.value==='local')list.refresh()
  pending.refresh()
}
function transmit() {
  perform(async()=>{
    const result=await issue<{sent:unknown[];deferred:string[]}>('film-delivery')
    notify('已递送 '+result.sent.length+' 份回执',result.deferred.length?'仍有 '+result.deferred.length+' 份待送':'本店回执已递清')
    update()
  },true)
}
function reset() {
  scope.value=state.value=refno.value=volume.value=list.search.value=''
  overdue.value=false
  jump.consume('volume','ref','desk')
}
function receive(r:Loan) {
  folder.value=''
  tab.value='local'
  reset()
  selected.value=r.id
  update()
}
watch(online,up=>{
  if(!up&&tab.value==='lookup')tab.value='local'
  pending.refresh()
})
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>{{counter?'凭单调阅':'调阅登记'}}</h1><p>{{storeShort(shop)}}　/　{{today}}　·　{{online?'阅卷中心已接通':'使用本店留存件'}}</p></div>
      <div class="actions">
        <button class="btn" @click="update"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" v-if="!counter" @click="jump.move('/hq/film-index')"><LibraryBig :size="16"/>档案总目</button>
        <button class="btn-primary" :disabled="!online" @click="tab='lookup'"><ScanSearch :size="16"/>按原单查件</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="tab==='local'" @click="tab='local'">调阅登记</button>
        <button :aria-pressed="tab==='lookup'" :disabled="!online" @click="tab='lookup'">总目检索</button>
        <button :aria-pressed="tab==='waiting'" @click="tab='waiting'">待送回执 {{pending.data.value?.items.length||0}}</button>
      </nav>
      <template v-if="tab==='local'">
        <div class="tools">
          <SearchInput v-model="list.search.value" placeholder="调阅号、卷名、用途或申请人" @submit="list.find"/>
          <select v-model="scope" aria-label="经办范围">
            <option value="">本店经办</option><option value="outlet">本店申请</option><option value="archive">本店保管</option>
          </select>
          <select v-model="state" aria-label="借阅进度">
            <option value="">全部进度</option>
            <option v-for="([name],k) in usage" :key="k" :value="k">{{name}}</option>
          </select>
          <input v-model.trim="refno" placeholder="原单编号" aria-label="原单编号">
          <label class="row-tight"><input type="checkbox" v-model="overdue">已逾期</label>
          <button class="btn-link" @click="reset">重置</button>
          <button v-if="volume" class="btn-link" @click="volume='';jump.consume('volume')">取消卷号筛选 · {{volume}}</button>
        </div>
        <RecordSet :source="list" label="没有符合条件的调阅登记" hint="从总目检索原业务号，按需选取同卷原件并申请调阅。">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr>
                <th>登记号</th><th>调阅人</th><th>保管店 / 卷</th><th>原件</th><th>进度</th>
                <th>限期</th><th>查看 / 印联</th><th class="stick">操作</th>
              </tr></thead>
              <tbody>
                <tr v-for="r in items" :key="r.id">
                  <td><button class="stub-number" @click="selected=r.id">{{r.id}}</button><span class="aux nowrap">{{stamp(r.opened)}}</span></td>
                  <td>{{r.reader}}<span class="aux">{{shortName(r.store_id)}}</span></td>
                  <td>{{shortName(r.branch)}}<span class="aux">{{r.label}}</span></td>
                  <td>{{r.originals}} 份<span class="aux mono">{{r.first_slip}}</span></td>
                  <td><StateTag :value="r.status" :terms="usage"/><span class="aux" v-if="r.pending_since">待递送</span></td>
                  <td class="nowrap">{{r.expires||'—'}}<span class="aux" v-if="r.returned">{{stamp(r.returned)}} 交还</span></td>
                  <td>{{r.view_count}} / {{r.print_count}}</td>
                  <td class="stick"><button class="btn-link" @click="selected=r.id">{{r.status==='requested'&&r.branch===shop.id?'核发':'查看'}}</button></td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <CatalogueSearch v-else-if="tab==='lookup'" ref="catalogue" :initial="refno" @created="receive" @folder="id=>folder=id"/>
      <template v-else>
        <div class="paper-control">
          <span>申请和回执随线路恢复一同递送。</span>
          <button class="btn" :disabled="working||!online||!pending.data.value?.items.length" @click="transmit"><ArrowLeftRight :size="15"/>立即递送</button>
        </div>
        <p role="alert" class="attention-line" v-if="reason">{{reason}}</p>
        <AsyncState :loading="pending.loading.value" :error="pending.error.value" :empty="!pending.data.value?.items.length"
          label="本店没有积压回执" @retry="pending.refresh">
          <div class="body-line" v-for="line in pending.data.value?.items" :key="line.id">
            <button class="stub-number" @click="selected=line.id">{{line.id}}</button>
            <span>{{shortName(line.store_id)}} · {{line.reader}}</span>
            <span>{{line.note}}<span class="aux">{{stamp(line.pending_since)}}</span></span>
            <StateTag :terms="usage" :value="line.status"/>
          </div>
        </AsyncState>
      </template>
    </div>
    <LoanDrawer v-if="selected" :key="selected" :id="selected" @close="selected='';jump.consume('id')" @refresh="update" @folder="id=>folder=id"/>
    <Registration v-if="folder" :code="folder" :counter="counter" @close="folder=''" @created="receive" @updated="update"/>
  </section>
</template>
