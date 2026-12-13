<script setup lang="ts">
import { computed, ref } from 'vue'
import { ListChecks, Pencil } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { subjects } from '@/core/register'
import { instructions, channels, criteria, phases, scopes, session, type Plan } from '@/core/pilots'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { useAction, notify } from '@/core/notices'
import { stamp, numeric } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Arrange from './Arrange.vue'
import Inspect from './Inspect.vue'
import TrialTraffic from './TrialTraffic.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const jump=useJump()
const path='pilots/'+props.id
const {data:plan,loading,error,refresh}=useRead<Plan>(path,current())
const {working,perform,reason}=useAction()
const page=ref('scope')
const next=ref('')
const editing=ref(false)
const inspecting=ref(false)
const actions:Record<string,string>={create:'登记',switch:'切换',revise:'修改',defer:'留原柜'}
const families=computed(()=>Array.from(new Set(plan.value?.services.map(r=>r.family))))
function changed() {
  editing.value=false
  next.value=''
  refresh()
  emit('changed')
}
function move(reason:string) {
  perform(async()=>{
    const result=await issue<Plan>(path+'/phase',{state:next.value,reason})
    notify(result.name+' · '+phases[result.state][0],reason)
    changed()
  },true)
}
function open(id:string) {
  jump.move('/hq/surveys',{id})
}
</script>

<template>
  <Modal drawer size="xl" :title="plan?.name||'分柜安排'" :subtitle="id" @close="emit('close')">
    <AsyncState :loading="loading&&!plan" :error="error" @retry="refresh">
      <div class="stack" v-if="plan">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="plan.state" :terms="phases"/>
            <span>{{plan.desk}} · {{plan.owner}}　优先级 {{plan.priority}}</span>
          </div>
          <div class="actions">
            <button class="btn" v-if="plan.state!=='closed'" @click="editing=true"><Pencil :size="15"/>修改安排</button>
            <button class="btn" @click="inspecting=true"><ListChecks :size="15"/>发起点收</button>
          </div>
        </div>
        <nav class="tabs">
          <button :aria-pressed="page==='scope'" @click="page='scope'">启用范围</button>
          <button :aria-pressed="page==='traffic'" @click="page='traffic'">取号与营业</button>
          <button :aria-pressed="page==='counts'" @click="page='counts'">点收单 · {{plan.surveys.length}}</button>
          <button :aria-pressed="page==='history'" @click="page='history'">办理记录</button>
        </nav>
        <template v-if="page==='scope'">
          <div class="split-fields">
            <dl class="slip-rows">
              <dt>日期</dt><dd>{{plan.from_date}} 至 {{plan.to_date||'长期'}}</dd>
              <dt>当地时段</dt><dd>{{session(plan)}}</dd>
              <dt>缺号时</dt><dd>{{plan.fallback?'查原档':'通知补领'}}</dd>
            </dl>
            <dl class="slip-rows">
              <template v-for="k in families" :key="k">
                <dt>{{subjects[k]}}</dt>
                <dd>{{plan.services.filter(r=>r.family===k).map(r=>channels[r.channel]).join('、')}}</dd>
              </template>
            </dl>
          </div>
          <p class="gloss" v-if="plan.note">{{plan.note}}</p>
          <p v-if="instructions[plan.state]" class="gloss">{{instructions[plan.state]}}</p>
          <div class="surface">
            <header class="section-heading"><h3>装订情况</h3>
              <button class="btn-link" @click="jump.move('/hq/editions',{desk:plan.desk,family:families[0]})">领册</button>
            </header>
            <div class="grid-wrap" v-if="plan.copies.length">
              <table class="grid-table">
                <thead><tr><th>领用桌</th><th>资料</th><th>至流水</th><th>装订时间</th><th>领用包</th></tr></thead>
                <tbody><tr v-for="r in plan.copies" :key="r.family">
                  <td>{{r.title}}</td><td>{{subjects[r.family]}}</td><td>{{r.last_release}}</td><td>{{stamp(r.installed)}}</td>
                  <td><button v-if="r.last_packet" class="stub-number"
                    @click="jump.move('/hq/editions',{id:r.last_packet,family:r.family})">{{r.last_packet}}</button></td>
                </tr></tbody>
              </table>
            </div>
            <p v-else class="body-line">本桌尚未领用上述资料。</p>
          </div>
          <div class="surface">
            <div class="section-heading"><h3>适用范围</h3></div>
            <div v-for="(r,i) in plan.rules" :key="i" class="body-line">
              <span>{{subjects[r.family]}}　·　{{criteria[r.kind]}}　{{r.value}}</span>
              <strong>{{r.disposition==='exclude'?'排除':'仅限'}}</strong>
            </div>
            <p v-if="!plan.rules.length" class="body-line">仅按岗位与时段安排。</p>
          </div>
        </template>
        <TrialTraffic v-if="page==='traffic'" :plan="plan"/>
        <template v-if="page==='counts'">
          <div class="surface grid-wrap" v-if="plan.surveys.length">
            <table class="grid-table">
              <thead><tr><th>点收日 / 单号</th><th>资料</th><th>范围</th><th>核对项</th><th>相符</th><th>有差异</th><th>点收人</th></tr></thead>
              <tbody><tr v-for="r in plan.surveys" :key="r.id">
                <td>{{r.as_of}}<p><button class="stub-number" @click="open(r.id)">{{r.id}}</button></p></td>
                <td>{{subjects[r.family]}}</td><td>{{scopes[r.operation]}}</td>
                <td>{{numeric(r.inspected)}}</td><td>{{numeric(r.agreed)}}</td><td>{{numeric(r.inspected-r.agreed)}}</td><td>{{r.clerk}}</td>
              </tr></tbody>
            </table>
          </div>
          <p v-else class="gloss">本次安排尚未发起点收。</p>
        </template>
        <template v-if="page==='history'">
          <article v-for="event in plan.history" :key="event.seq" class="surface">
            <div class="section-heading">
              <h3>{{actions[event.action]||event.action}}　·　{{event.operator}}</h3>
              <span>{{stamp(event.changed_at)}}</span>
            </div>
            <div class="body-line">
              <span>{{event.reason||'—'}}</span>
              <div class="row-tight">
                <template v-if="event.previous&&event.previous!==event.target">
                  <StateTag :value="event.previous" :terms="phases"/> →
                </template>
                <StateTag :value="event.target" :terms="phases"/>
              </div>
            </div>
          </article>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="plan?.next.length">
        <button v-if="plan.state==='paused'" class="btn-primary" @click="next='resume'">恢复</button>
        <button v-for="(target,i) in plan.next" :key="target" :class="i?'btn':'btn-primary'" @click="next=target">
          {{phases[target][0]}}
        </button>
      </template>
    </template>
  </Modal>
  <Arrange v-if="editing&&plan" :desk="plan.desk" :family="families[0]" :plan="plan" @close="editing=false" @done="changed"/>
  <Inspect v-if="inspecting" :trial="id" @close="inspecting=false" @done="open"/>
  <OfficeNote v-if="next" :title="next==='resume'?'恢复安排':'切换至'+phases[next][0]" :subtitle="plan?.name"
    :pending="working" :danger="next==='closed'" :error="reason" prompt="切换事由" @close="next='';reason=''" @save="move">
    <p class="gloss">{{instructions[next]}}</p>
  </OfficeNote>
</template>
