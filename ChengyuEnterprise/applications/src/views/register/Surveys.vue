<script setup lang="ts">
import { ref } from 'vue'
import { ClipboardList, Plus, RefreshCw } from 'lucide-vue-next'
import { current } from '@/core/district'
import { subjects, columns } from '@/core/register'
import { scopes, remedies, type Trial, type Survey, type Task } from '@/core/pilots'
import { today, shop, storeShort } from '@/core/station'
import { numeric } from '@/core/format'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Inspect from './Inspect.vue'
import SurveyDesk from './SurveyDesk.vue'

const jump=useJump()
const trial=ref(jump.read('trial'))
const family=ref('')
const day=ref('')
const scope=ref('')
const owner=ref('')
const tasks=ref(false)
const create=ref(false)
const id=ref(jump.read('id'))
const line=ref(0)
const plans=useList<Trial>('pilots',current(),{size:100})
const all=useList<Survey>('surveys',current(()=>({
  family:family.value,as_of:day.value,operation:scope.value,trial:trial.value,
})),{enabled:()=>!tasks.value})
const pending=useList<Task>('pilot-tasks',current(()=>({responsible:owner.value,trial:trial.value})))
function refresh(){
  if(!tasks.value)all.refresh()
  pending.refresh()
}
function reset(){
  trial.value=family.value=day.value=scope.value=owner.value=''
  jump.consume('trial')
}
function open(key:string,position=0){
  if(create.value){
    create.value=false
    tasks.value=false
    reset()
    refresh()
  }
  line.value=position
  id.value=key
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>开门点收</h1><p>{{storeShort(shop)}}　/　{{today}}　·　柜前资料核对</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="jump.move('/hq/pilots')"><ClipboardList :size="16"/>分柜安排</button>
        <button class="btn-primary" @click="create=true"><Plus :size="16"/>发起点收</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="!tasks" @click="tasks=false">点收单</button>
        <button :aria-pressed="tasks" @click="tasks=true">本店待办 · {{numeric(pending.total.value)}}</button>
      </nav>
      <div class="tools">
        <select v-model="trial" aria-label="柜组安排"><option value="">全部安排</option>
          <option v-for="p in plans.items.value" :key="p.id" :value="p.id">{{p.name}} · {{p.desk}}</option>
        </select>
        <input v-if="tasks" aria-label="承办人" placeholder="承办人" v-model.trim="owner">
        <template v-else>
          <select v-model="family" aria-label="资料类别"><option value="">全部资料</option>
            <option v-for="(name,key) in subjects" :key="key" :value="key">{{name}}</option>
          </select>
          <select v-model="scope" aria-label="核对范围"><option value="">全部范围</option>
            <option v-for="(name,key) in scopes" :key="key" :value="key">{{name}}</option>
          </select>
          <label class="row-tight">点收日 <input type="date" v-model="day"></label>
        </template>
        <button class="btn-link" @click="reset">重置</button>
      </div>
      <RecordSet v-if="tasks" :source="pending" label="当前没有待办项">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>柜组安排</th><th>资料</th><th>项目</th><th>栏目</th><th>处理</th><th>承办人</th><th></th></tr></thead>
            <tbody>
              <tr v-for="q in items" :key="q.survey+'-'+q.position">
                <td>{{q.name}}<p class="subtle mono">{{q.survey}} · {{q.position}}</p></td>
                <td>{{subjects[q.family]}}</td><td>{{q.title}}<p class="subtle">{{q.local_no}}</p></td>
                <td>{{q.field==='*'?'整项':columns[q.field]||q.field}}</td>
                <td><StateTag :terms="remedies" :value="q.resolution"/></td><td>{{q.responsible||'—'}}</td>
                <td><button class="btn-link" @click="open(q.survey,q.position)">查看差异</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else :source="all" label="未找到点收单" hint="发起点收即可对照门店主档和已装订册页。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>柜组安排 / 单号</th><th>点收日</th><th>类别与范围</th><th>至流水</th><th class="num">核对项</th>
              <th class="num">一致</th><th class="num">有变</th><th class="num">新增</th><th class="num">缺项</th><th></th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="btn-link" @click="open(r.id)">{{r.name}}</button><p class="subtle mono">{{r.id}}</p></td>
              <td>{{r.as_of}}<p class="subtle">{{r.clerk}}</p></td>
              <td>{{subjects[r.family]}} · {{r.desk}}<p class="subtle">{{scopes[r.operation]}}</p></td>
              <td>{{r.last_release}}</td><td class="num">{{numeric(r.inspected)}}</td>
              <td class="num">{{numeric(r.agreed)}}</td><td class="num">{{numeric(r.changed)}}</td>
              <td class="num">{{numeric(r.added)}}</td><td class="num">{{numeric(r.absent)}}</td>
              <td><button class="btn-link" @click="open(r.id)">查办</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <Inspect v-if="create" :trial="trial" :initial="family" @close="create=false" @done="open"/>
    <SurveyDesk v-if="id" :id="id" :line="line" @close="id='';jump.consume('id')" @changed="refresh"/>
  </section>
</template>
