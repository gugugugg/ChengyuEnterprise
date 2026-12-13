<script setup lang="ts">
import { computed,ref } from 'vue'
import { areas,clock,percent,stages,postDock,type Diary,type Lane,type Card,type Slot } from '@/core/receiving'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import LaneEditor from './LaneEditor.vue'

const props=defineProps<{data:Diary}>()
const emit=defineEmits<{open:[ref:string];changed:[]}>()
const {working,perform,reason}=useAction()
const selected=ref('')
const lane=computed(()=>props.data.lanes.find(r=>r.code===selected.value))
const editing=ref(false)
const target=ref<Slot>()
const pause=ref(false)
const start=ref('')
const end=ref('')
const note=ref('')
const axis=computed(()=>{
  const low=Math.min(...props.data.lanes.map(r=>r.opens),360)
  const high=Math.max(...props.data.lanes.map(r=>r.closes),1080)
  const first=Math.floor(low/120)*120
  const last=Math.ceil(high/120)*120
  return {first,last,ticks:Array.from({length:(last-first)/120},(_,i)=>first+120*i)}
})
function block(first:number,end:number) {
  const range=axis.value.last-axis.value.first
  return {left:(first-axis.value.first)*100/range+'%',width:(end-first)*100/range+'%'}
}
function title(r:Card) {
  return [r.plate||r.carrier,r.from+'–'+r.to,'开卸 '+r.arrival,'清场 '+r.release].join('　')
}
function plate(r:Card) {
  const label=r.plate||r.carrier
  if(r.duration<28)return ''
  if(r.duration<65)return r.plate?label.slice(-3):label.slice(0,2)
  return label
}
function maintenance(r?:Slot) {
  target.value=r
  editing.value=true
}
function saved(){
  editing.value=false
  emit('changed')
}
function stopAt(l:Lane){
  start.value=l.gaps[0]?.start||clock(l.opens)
  end.value=l.gaps[0]?.end||clock(l.closes)
  note.value=''
  pause.value=true
}
function book(){
  perform(async()=>{
    await postDock('closures',{bay:selected.value,day:props.data.date,starts:start.value,ends:end.value,reason:note.value})
    notify('停用时段已登记',selected.value)
    pause.value=false
    emit('changed')
  },true)
}
function remove(ref:string) {
  perform(async()=>{
    await postDock('closures/'+ref+'/cancel')
    emit('changed')
  })
}
</script>

<template>
  <div class="paper-control">
    <div class="key">
      <span><i/>待到</span><span><i class="occupied"/>作业中</span>
      <span><i class="done"/>卸毕</span><span><i class="clean"/>清洁</span><span><i class="halt"/>停用</span>
    </div>
    <button class="btn-link" @click="maintenance()">增开月台</button>
  </div>
  <div class="grid-wrap">
    <div class="ticks">
      <div class="ruler"><span>月台 / 温层</span><div class="times">
        <span v-for="t in axis.ticks" :key="t">{{clock(t)}}</span>
      </div><span>占用率</span></div>
      <div class="ruler line" v-for="l in data.lanes" :key="l.code">
        <div>
          <button class="btn-link" @click="selected=l.code">{{l.code}}　{{l.name}}</button>
          <p class="subtle">{{areas[l.area]}}　{{l.crew}}</p>
        </div>
        <div class="track" :class="{tall:l.overlaps.length}">
          <div class="open" :style="block(l.opens,l.closes)"/>
          <i v-for="t in axis.ticks" :key="t" class="hair" :style="block(t,t)"/>
          <button v-for="s in l.closures" :key="s.ref" class="band halt" :style="block(s.start,s.end)"
            :title="s.reason" @click="selected=l.code">{{s.reason}}</button>
          <template v-for="(r,i) in l.arrivals" :key="r.id">
            <button class="band" :class="{stacked:l.overlaps.length,occupied:['waiting','active'].includes(r.stage),done:['verified','cleared'].includes(r.stage),
              split:l.overlaps.length&&i%2}" :style="block(r.appointment,r.planned_end)" :title="title(r)"
              :aria-label="title(r)" @click="emit('open',r.id)">{{plate(r)}}</button>
            <i class="band clean" :class="{stacked:l.overlaps.length,split:l.overlaps.length&&i%2}" :style="block(r.planned_end,r.release_at)" :title="'清洁至 '+r.release"/>
          </template>
          <span v-if="l.status!=='open'" class="offline">未开放</span>
        </div>
        <div>
          <b>{{percent(l.utilization_bp)}}</b>
          <p v-if="l.overlaps.length" class="conflict">{{l.overlaps.length}} 处交叠</p>
          <p v-else class="subtle">{{l.arrivals.length}} 车</p>
        </div>
      </div>
    </div>
  </div>
  <Modal v-if="lane" :title="lane.name+'　'+lane.code" :subtitle="data.date+' · '+areas[lane.area]+' · '+lane.crew"
    @close="selected=''">
    <div class="stack">
      <dl class="stub-list">
        <dt>开放</dt><dd>{{clock(lane.opens)}}–{{clock(lane.closes)}} · {{lane.status==='open'?'在用':'暂停'}}</dd>
        <dt>设备</dt><dd>{{lane.lift?'有升降台':'平面接货'}}　限长 {{lane.trailer_max/1000}} 米</dd>
        <dt>清洁间隔</dt><dd>{{lane.cleanup}} 分钟</dd>
        <dt>最长空档</dt><dd>{{lane.longest}} 分钟</dd>
      </dl>
      <div class="actions">
        <b>可用时段</b>
        <span v-for="g in lane.gaps" :key="g.start">{{g.start}}–{{g.end}}　{{g.minutes}} 分钟</span>
      </div>
      <div v-for="a in lane.arrivals" :key="a.id" class="paper-control">
        <button class="btn-link" @click="emit('open',a.id)">{{a.carrier}} {{a.plate}}</button>
        <StateTag :terms="stages" :value="a.stage"/>
        <span>{{a.arrival}}–{{a.finish}}　清场 {{a.release}}</span>
      </div>
      <p v-for="r in lane.overlaps" :key="r.second" class="conflict">{{r.first}} 与 {{r.second}} 交叠 {{r.minutes}} 分钟</p>
      <div v-for="s in lane.closures" :key="s.ref" class="paper-control">
        <span>{{clock(s.start)}}–{{clock(s.end)}}</span><b>{{s.reason}}</b>
        <button class="btn-link" :disabled="working" @click="remove(s.ref)">解除停用</button>
      </div>
    </div>
    <template #actions>
      <button class="btn" @click="maintenance(lane)">月台设置</button>
      <button class="btn-primary" @click="stopAt(lane)">登记临时停用</button>
    </template>
  </Modal>
  <Modal v-if="pause" title="登记临时停用" :subtitle="selected+' · '+data.date" submit="登记"
    :error="reason" :pending="working" @submit="book" @close="pause=false">
    <div class="form-grid">
      <label class="field"><span>起始</span><input type="time" v-model="start" required></label>
      <label class="field"><span>结束</span><input type="time" v-model="end" required></label>
      <label class="field span-all"><span>原因</span><input v-model.trim="note" required placeholder="检修、交班或场地占用"></label>
    </div>
  </Modal>
  <LaneEditor v-if="editing" :slot-data="target" @close="editing=false" @saved="saved"/>
</template>

<style scoped>
.ticks { min-width: 830px; padding: 0 var(--space) 14px }
.ruler { display: grid; grid-template-columns: 146px 1fr 73px; color: var(--quiet); font-size: 12px; gap: 15px; align-items: center }
.times { display:flex; padding-block: 10px }
.times span { flex: 1 }
.line { padding: 12px 0; border-top: 1px solid var(--rule) }
.line p { margin-top: 4px }
.line b { font: 550 15px var(--font-number); color: var(--ink) }
.track { position:relative; height: 38px; background: var(--page); border-radius: 4px; overflow: hidden }
.track > * { position:absolute; inset-block:0 }
.open { background: var(--mist) }
.hair { border-left: 1px solid var(--line) }
.track .band { top: 4px; bottom: 4px; display:block; white-space: nowrap; text-align:left;
  color:var(--sheet); font-size:12px; overflow:hidden; padding-inline:2px; border-radius:2px }
.track.tall { height: 52px }
.track .stacked { bottom: 27px; text-align: center }
.track .split { top: 27px; bottom: 4px }
.key { display:flex; flex-wrap: wrap; gap: 16px; color:var(--quiet); font-size: 13px }
.key i { display:inline-block; width:11px; height:11px; vertical-align:middle; border-radius: 2px; margin-right:5px }
.band,.key i { background:var(--blue) }
.track .occupied,.key .occupied { background: var(--sea) }
.track .done,.key .done { background: var(--quiet) }
.track .clean,.key .clean { background: #ebbd75; min-width: 0; padding:0 }
.track .halt,.key .halt { background: repeating-linear-gradient(45deg,#a5583b,#a5583b 4px,#ba795b 4px,#ba795b 8px) }
.offline { inset:0; background:var(--line); padding:8px }
.conflict { color: var(--copper) }
</style>
