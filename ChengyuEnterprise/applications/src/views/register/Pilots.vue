<script setup lang="ts">
import { ref } from 'vue'
import { ListChecks, Plus, Signpost } from 'lucide-vue-next'
import { current } from '@/core/district'
import { subjects } from '@/core/register'
import { phases, session, type Trial, type Plan } from '@/core/pilots'
import { shop, storeShort, today } from '@/core/station'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import Arrange from './Arrange.vue'
import TryService from './TryService.vue'
import TrialDesk from './TrialDesk.vue'

const jump=useJump()
const desk=ref(jump.read('desk'))
const family=ref(jump.read('family'))
const state=ref('')
const owner=ref('')
const arrange=ref(false)
const routing=ref(false)
const id=ref(jump.read('id'))
const list=useList<Trial>('pilots',current(()=>({
  desk:desk.value,family:family.value,state:state.value,owner:owner.value,
})))
function reset(){
  desk.value=family.value=state.value=owner.value=''
  jump.consume('desk','family')
}
function open(data:Plan){
  arrange.value=false
  id.value=data.id
  reset()
  list.page.value=1
  list.refresh()
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>分柜启用</h1><p>{{storeShort(shop)}}　/　{{today}}　·　岗位与资料切换</p></div>
      <div class="actions">
        <button class="btn" @click="jump.move('/hq/surveys')"><ListChecks :size="16"/>开门点收</button>
        <button class="btn" @click="routing=true"><Signpost :size="16"/>预查岗位</button>
        <button class="btn-primary" @click="arrange=true"><Plus :size="16"/>登记安排</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="!state" @click="state=''">全部安排</button>
        <button v-for="([name],key) in phases" :key="key" :aria-pressed="state===key" @click="state=key">{{name}}</button>
      </nav>
      <div class="tools">
        <input aria-label="柜组桌号" placeholder="柜组桌号" v-model.trim="desk">
        <select aria-label="资料类别" v-model="family"><option value="">全部资料</option>
          <option v-for="(name,k) in subjects" :key="k" :value="k">{{name}}</option>
        </select>
        <input aria-label="负责人" placeholder="负责人" v-model.trim="owner">
        <button class="btn-link" @click="reset">重置</button>
      </div>
      <RecordSet :source="list" label="未找到柜组安排" hint="登记桌号和使用岗位，再选择并行核对或试用。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>启用安排</th><th>桌号</th><th>营业日</th><th>时段</th><th>优先级</th><th>负责人</th><th>进度</th><th></th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="btn-link" @click="id=r.id">{{r.name}}</button><p class="mono subtle">{{r.id}}</p></td>
              <td>{{r.desk}}</td><td>{{r.from_date}}<p class="subtle">至 {{r.to_date||'长期'}}</p></td>
              <td>{{session(r)}}</td><td>{{r.priority}}</td><td>{{r.owner}}</td>
              <td><StateTag :value="r.state" :terms="phases"/></td><td><button class="btn-link" @click="id=r.id">查办</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <Arrange v-if="arrange" :desk="desk" :family="family" @close="arrange=false" @done="open"/>
    <TryService v-if="routing" :initial="family" @close="routing=false" @open="routing=false;id=$event"/>
    <TrialDesk v-if="id" :id="id" @close="id='';jump.consume('id')" @changed="list.refresh"/>
  </section>
</template>
