<script setup lang="ts">
import { computed, ref } from 'vue'
import { FileInput, Plus, RefreshCw } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { useRead, useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { notify, useAction } from '@/core/notices'
import { stamp } from '@/core/format'
import { shop, storeShort, today } from '@/core/station'
import { identities, modes, type Badge, type Desk, type Reader, type Collection } from '@/core/roster'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import People from './People.vue'
import ReaderForm from './ReaderForm.vue'
import SourceBook from './SourceBook.vue'
import Take from './Take.vue'
import CollectionSheet from './CollectionSheet.vue'

const jump=useJump()
const id=ref(jump.read('collect'))
const tab=ref(jump.read('tab','devices'))
const device=ref('')
const sheet=ref('')
const reader=ref<Reader>()
const showing=ref('')
const status=ref('')
const kind=ref('')
const active=ref(true)
const badge=ref('')
const staff=ref('')
const starts=ref(today.value)
const close=ref('')
const key=ref('')
const note=ref('')
const {reason,working,perform}=useAction()
const tabs={devices:'卡钟',cards:'工牌',collect:'交接簿'}
const {data,error,loading,refresh}=useRead<Desk>('roster/readers',current())
const badgeList=useList<Badge>('roster/badges',current(()=>({day:active.value?today.value:''})),{
  enabled:()=>tab.value==='cards',
})
const records=useList<Collection>('roster/collections',current(()=>({
  device:device.value,state:status.value,origin:kind.value,
})),{enabled:()=>tab.value==='collect'})
const profiles=computed(()=>data.value?.items||[])
function change(){
  sheet.value=''
  refresh()
  if(tab.value==='cards')badgeList.refresh()
  if(tab.value==='collect')records.refresh()
}
function modify(item?:Reader){
  reader.value=item
  sheet.value='reader'
}
function sign(item?:Badge) {
  key.value=item?.id||''
  badge.value=item?.badge||''
  staff.value=item?.staff||''
  starts.value=item?.valid_from||today.value
  close.value=item?today.value:''
  note.value=''
  reason.value=''
  sheet.value='badge'
}
function confirm(){
  perform(async()=>{
    const settings={through:close.value,note:note.value}
    const issued=key.value
      ?await issue<Badge>('roster/badges/'+key.value+'/collect',settings)
      :await issue<Badge>('roster/badges',{...settings,valid_from:starts.value,staff:staff.value,badge:badge.value})
    notify(key.value?'工牌已交回':'工牌已发出',issued.badge+' · '+issued.staff)
    tab.value='cards'
    change()
  },true)
}
function enter(code:string){
  showing.value=code
  sheet.value='book'
}
function transfer(machine=''){
  showing.value=machine
  sheet.value='take'
}
function open(receipt:string){
  change()
  id.value=receipt
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div>
        <h1>门岗收带</h1>
        <p>{{storeShort(shop)}}　/　{{today}}　{{data?.online||0}} 台在用　{{data?.pending||0}} 笔待抄</p>
      </div>
      <div class="actions">
        <button class="btn" @click="change"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="modify()"><Plus :size="16"/>登记卡钟</button>
        <button class="btn" @click="sign()">发工牌</button>
        <button class="btn-primary" :disabled="!profiles.length" @click="transfer()"><FileInput :size="16"/>交接收带</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(label,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{label}}</button>
      </nav>
      <AsyncState v-if="tab==='devices'" :loading="loading" :error="error" :empty="!profiles.length"
        label="门岗还未接入卡钟" hint="按员工通道登记卡钟和工牌，先打卡留底，再由班长集中抄收。" @retry="refresh">
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>通道 / 机号</th><th>机型</th><th>卷 / 号</th><th>校时</th><th>原始时印</th>
              <th>上次抄带</th><th class="num">待抄</th><th/></tr></thead>
            <tbody><tr v-for="r in profiles" :key="r.code">
              <td><button class="btn-link" @click="enter(r.code)">{{r.name}}</button>
                <p class="subtle">{{r.code}} · {{r.enabled?'在用':'停用'}}</p></td>
              <td>{{r.model}}<p class="subtle">{{r.speed}} 波特 · 每页 {{r.rows_per_page}} 行</p></td>
              <td>{{r.reel}} / {{r.number}}</td><td>{{r.adjustment>0?'+':''}}{{r.adjustment}} 秒</td>
              <td>{{r.marks}} 笔 · {{r.badges}} 张工牌<p class="subtle">{{stamp(r.last)}}</p></td>
              <td>{{stamp(r.last_read)}}</td><td class="num"><b>{{r.pending}}</b></td>
              <td><div class="actions">
                <button class="btn-link" @click="modify(r)">设置</button>
                <button class="btn-link" @click="enter(r.code)">打卡</button>
                <button class="btn-link" @click="transfer(r.code)">抄带</button>
              </div></td>
            </tr></tbody>
          </table>
        </div>
      </AsyncState>
      <template v-else-if="tab==='cards'">
        <div class="tools">
          <SearchInput v-model="badgeList.search.value" placeholder="工牌、工号或姓名" @submit="badgeList.find"/>
          <label class="row-tight"><input type="checkbox" v-model="active">当日有效</label>
        </div>
        <RecordSet :source="badgeList" label="未查到发牌记录">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>工牌号</th><th>领牌人</th><th>岗位</th><th>有效日</th><th>发牌</th><th>交回</th>
                <th>说明</th><th/></tr></thead>
              <tbody><tr v-for="b in items" :key="b.id">
                <td><b>{{b.badge}}</b><p class="subtle">{{b.id}}</p></td>
                <td>{{b.name}}<p class="subtle">{{b.staff}}</p></td><td>{{b.role}}</td>
                <td>{{b.valid_from}} 至 {{b.through||'长期'}}</td><td>{{stamp(b.issued)}}</td>
                <td>{{stamp(b.retired)}}</td><td>{{b.note}}</td>
                <td><button v-if="!b.retired" class="btn-link" @click="sign(b)">收回</button></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <template v-else>
        <div class="tools">
          <SearchInput v-model="records.search.value" placeholder="交接单号或事由" @submit="records.find"/>
          <select v-model="device" aria-label="机号">
            <option value="">所有机号</option>
            <option v-for="r in profiles" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}</option>
          </select>
          <select v-model="status" aria-label="签收状态">
            <option value="">全部状态</option>
            <option v-for="k in ['draft','signed','returned']" :value="k" :key="k">{{identities[k][0]}}</option>
          </select>
          <select v-model="kind" aria-label="来源">
            <option value="">全部来源</option>
            <option v-for="(name,k) in modes" :key="k" :value="k">{{name}}</option>
          </select>
        </div>
        <RecordSet :source="records" label="未查到交接单">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>交接单</th><th>收带人</th><th>方式</th><th>原带 / 收录</th><th>待查</th><th>签入 / 已有</th>
                <th>主管</th><th>状态</th><th/></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><button class="btn-link" @click="open(r.id)">{{r.subject}}</button><p class="subtle">{{r.id}}</p></td>
                <td>{{r.operator}}<p class="subtle">{{stamp(r.opened)}}</p></td>
                <td>{{modes[r.origin]}} · {{r.consoles}} 台</td>
                <td>{{r.presented}} / {{r.total}}</td><td>{{r.unassigned}}</td><td>{{r.posted}} / {{r.repeats}}</td>
                <td>{{r.signature||'—'}}</td><td><StateTag :terms="identities" :value="r.state"/></td>
                <td><button class="btn-link" @click="open(r.id)">调阅</button></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </template>
    </div>
    <Modal v-if="sheet==='badge'" :title="key?'收回工牌':'发工牌'" :submit="key?'确认收回':'登记发牌'"
      :pending="working" :error="reason" @close="sheet=''" @submit="confirm">
      <div class="form-grid">
        <label class="field"><span>工牌号</span>
          <input v-model.trim="badge" required maxlength="8" placeholder="保留前置零" :readonly="!!key" autofocus>
        </label>
        <label class="field"><span>领牌人</span><People v-model="staff" required :disabled="!!key"/></label>
        <label class="field"><span>首日</span><input v-model="starts" type="date" required :readonly="!!key"></label>
        <label class="field"><span>最后有效日</span><input type="date" v-model="close" :required="!!key" :min="starts"></label>
        <label class="field span-all"><span>经办说明</span><input v-model.trim="note"></label>
      </div>
    </Modal>
    <ReaderForm v-if="sheet==='reader'" :device="reader" @close="sheet=''" @save="change"/>
    <SourceBook v-if="sheet==='book'" :code="showing" @close="sheet=''" @change="refresh"
      @open="open" @copy="transfer(showing)"/>
    <Take v-if="sheet==='take'" :code="showing" :machines="profiles" @close="sheet=''" @save="open"/>
    <CollectionSheet v-if="id" :id="id" @close="id=''" @change="change"/>
  </section>
</template>
