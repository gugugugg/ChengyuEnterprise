<script setup lang="ts">
import { computed, ref } from 'vue'
import { BookOpenCheck, RefreshCw, ScanLine } from 'lucide-vue-next'
import { current } from '@/core/district'
import { subjects, numberTypes, masterStates, releaseNames, type Alias, type Catalogue, type Subject, type Distribution } from '@/core/register'
import { today, shop, storeShort } from '@/core/station'
import { numeric, stamp } from '@/core/format'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DossierDrawer from './DossierDrawer.vue'
import MatchCode from './MatchCode.vue'

const jump=useJump()
const family=ref(jump.read('family')||'item')
const selected=ref(Number(jump.read('id')))
const page=ref('objects')
const state=ref('')
const batch=ref('')
const channel=ref('')
const day=ref(today.value)
const start=ref('')
const through=ref('')
const resolve=ref<string>()
const master=useRead<Catalogue>('register',current())
const totals=computed(()=>master.data.value?.families.find(f=>f.family===family.value))
const objects=useList<Subject>('register/objects',current(()=>({
  family:family.value,state:state.value,batch:batch.value,
})),{enabled:()=>page.value==='objects'})
const aliases=useList<Alias>('register/aliases',current(()=>({
  family:family.value,channel:channel.value,as_of:day.value,
})),{enabled:()=>page.value==='aliases'})
const records=useList<Distribution>('register/releases',current(()=>({
  family:family.value,after:start.value,to:through.value,
})),{enabled:()=>page.value==='release'})
function refresh() {
  master.refresh()
  if(page.value==='objects')objects.refresh()
  if(page.value==='aliases')aliases.refresh()
  if(page.value==='release')records.refresh()
}
function open(id:number) {
  resolve.value=undefined
  selected.value=id
}
function clear() {
  channel.value=start.value=through.value=batch.value=state.value=''
  day.value=today.value
  objects.search.value=aliases.search.value=''
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>主档与对照号</h1><p>{{storeShort(shop)}}　/　中心已核发资料</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="jump.move('/hq/editions',{family})"><BookOpenCheck :size="16"/>柜组领册</button>
        <button class="btn-primary" @click="resolve=''"><ScanLine :size="16"/>按号实查</button>
      </div>
    </header>
    <dl class="paper-band">
      <div><dt>{{subjects[family]}}档案</dt><dd>{{numeric(totals?.objects||0)}}</dd></div>
      <div><dt>在用</dt><dd>{{numeric(totals?.active||0)}}</dd></div>
      <div><dt>修订过</dt><dd>{{numeric(totals?.amended||0)}}</dd></div>
      <div><dt>中心最新流水</dt><dd>{{numeric(master.data.value?.last_release)}}</dd></div>
    </dl>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="page==='objects'" @click="page='objects'">中心主档</button>
        <button :aria-pressed="page==='aliases'" @click="page='aliases'">对照号</button>
        <button :aria-pressed="page==='release'" @click="page='release'">核发流水</button>
      </nav>
      <div class="tools">
        <select aria-label="资料类别" v-model="family">
          <option v-for="(name,k) in subjects" :key="k" :value="k">{{name}}</option>
        </select>
        <template v-if="page==='objects'">
          <SearchInput v-model="objects.search.value" placeholder="名称、编号、条码或卡号" @submit="objects.find"/>
          <select aria-label="当前状态" v-model="state"><option value="">全部状态</option>
            <option v-for="([name],k) in masterStates" :key="k" :value="k">{{name}}</option>
          </select>
          <input v-model.trim="batch" aria-label="交接簿号" placeholder="最后交接簿号">
        </template>
        <template v-if="page==='aliases'">
          <SearchInput v-model="aliases.search.value" placeholder="对照号" @submit="aliases.find"/>
          <select v-model="channel" aria-label="对照类别"><option value="">全部对照号</option>
            <option v-for="(name,k) in numberTypes" :key="k" :value="k">{{name}}</option>
          </select>
          <label class="row-tight">有效日 <input v-model="day" type="date"></label>
        </template>
        <template v-if="page==='release'">
          <label class="row-tight">流水号大于 <input type="number" v-model="start" min="0"></label>
          <label class="row-tight">至 <input type="number" v-model="through" min="0"></label>
        </template>
        <button class="btn-link" @click="clear">重置</button>
      </div>
      <RecordSet v-if="page==='objects'" :source="objects" label="本店暂无匹配的中心主档" hint="交接簿经复核、核发后收录。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>中心号</th><th>主档</th><th>归档依据</th><th>状态</th><th>版次</th><th>生效日</th><th>交接簿</th></tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.object_id">
                <td>{{r.object_id}}</td>
                <td><button class="btn-link" @click="open(r.object_id)">{{r.title}}</button><p class="subtle mono">{{r.local_no}}</p></td>
                <td>{{r.ref_key||'—'}}</td><td><StateTag :value="r.state" :terms="masterStates"/></td>
                <td>{{r.revision}}</td><td>{{r.effective}}</td>
                <td><button class="stub-number" @click="jump.move('/hq/register',{id:r.last_batch})">{{r.last_batch}}</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else-if="page==='aliases'" :source="aliases" label="所选期间未登记对照号">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>对照号</th><th>类别</th><th>对应主档</th><th class="num">倍数</th><th>使用日</th><th>登记人</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.assignment">
                <td class="mono">{{r.display_text}}</td><td>{{numberTypes[r.channel]||r.channel}}</td>
                <td><button class="btn-link" @click="open(r.object_id)">{{r.title}}</button><p class="subtle mono">{{r.local_no}}</p></td>
                <td class="num">{{numeric(r.factor)}}</td><td>{{r.starts}} 至 {{r.ends||'长期'}}</td><td>{{r.issuer}}</td>
                <td><button class="btn-link" @click="resolve=r.display_text">实查</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else :source="records" label="未找到核发流水">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>流水号</th><th>业务</th><th>本店编号</th><th>版次</th><th>生效日</th><th>交接簿</th><th>发布</th></tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.no">
                <td>{{r.no}}</td><td>{{releaseNames[r.kind]||r.kind}}</td>
                <td><button class="stub-number" @click="open(r.object_id)">{{r.local_no}}</button></td>
                <td>{{r.revision}}</td><td>{{r.effective}}</td>
                <td><button class="stub-number" @click="jump.move('/hq/register',{id:r.document})">{{r.document}}</button></td>
                <td>{{r.publisher}}<p class="subtle">{{stamp(r.ready_at)}}</p></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <DossierDrawer v-if="selected" :id="selected" @changed="refresh" @close="selected=0;jump.consume('id')"/>
    <MatchCode v-if="resolve!==undefined" :initial="resolve" :family="family" :day="day||today" :channel="channel"
      @close="resolve=undefined" @open="open"/>
  </section>
</template>
