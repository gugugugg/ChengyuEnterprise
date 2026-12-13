<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { subjects, separate } from '@/core/register'
import { channels, criteria, type Options, type Plan, type Rule } from '@/core/pilots'
import { operator, today, shop, storeShort } from '@/core/station'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{desk:string;family:string;plan?:Plan}>()
const emit=defineEmits<{close:[];done:[data:Plan]}>()
const {data:options,error}=useRead<Options>('pilots/options',current())
const {working,perform,reason}=useAction()
const desk=ref(props.plan?.desk||props.desk||'front')
const title=ref(props.plan?.name||storeShort(shop.value)+' · '+subjects[props.family||'item']+'柜组启用')
const from=ref(props.plan?.from_date||today.value)
const to=ref(props.plan?.to_date||'')
const starts=ref(props.plan?.starts||'')
const ends=ref(props.plan?.ends||'')
const owner=ref(props.plan?.owner||operator.value)
const fallback=ref(props.plan?!!props.plan.fallback:true)
const priority=ref(props.plan?.priority??1)
const note=ref(props.plan?.note||'')
const selected=ref(props.plan?.services.map(r=>r.family+'/'+r.channel)||[
  ({vendor:'vendor/purchasing',member:'member/counter',campaign:'campaign/counter'} as Record<string,string>)[props.family]||'item/counter',
])
const list=ref<Rule[]>(props.plan?.rules.map(r=>({...r}))||[])
const family=ref(props.family||'item')
const kind=ref('number')
const action=ref('include')
const term=ref('')
const description=ref('')
const services=computed(()=>{
  const grouped:Record<string,string[]>={}
  for(const item of selected.value){
    const [family,channel]=item.split('/')
    grouped[family] ||= []
    grouped[family].push(channel)
  }
  return Object.entries(grouped).map(([family,channels])=>({family,channels}))
})
function append(){
  for(const value of separate(term.value)){
    const existing=list.value.find(r=>r.family===family.value&&r.kind===kind.value&&r.value===value)
    if(existing)existing.disposition=action.value
    else list.value.push({family:family.value,kind:kind.value,value,disposition:action.value})
  }
  term.value=''
}
function save(){
  perform(async()=>{
    if(term.value.trim())append()
    const removed=(props.plan?.rules||[]).filter(old=>!list.value.some(r=>
      r.kind===old.kind&&r.family===old.family&&r.value===old.value,
    )).map(r=>({...r,disposition:'remove'}))
    const rules=[...removed,...list.value].map(r=>({
      action:r.disposition,family:r.family,kind:r.kind,values:[r.value],
    }))
    const item=await issue<Plan>(props.plan?'pilots/'+props.plan.id+'/scope':'pilots',{
      desk:desk.value,name:title.value,owner:owner.value,from_date:from.value,to_date:to.value||null,
      starts:starts.value||null,ends:ends.value||null,note:note.value,priority:priority.value,
      fallback:fallback.value,services:services.value,rules,reason:description.value,
    })
    notify(props.plan?'已修改启用范围':'已登记安排',item.name)
    emit('done',item)
  },true)
}
</script>

<template>
  <Modal :title="plan?'修改安排':'登记柜组安排'" :subtitle="shop.name" size="xl" :submit="plan?'保存安排':'登记安排'"
    :pending="working" :disabled="!selected.length" :error="reason||error" @close="emit('close')" @submit="save">
    <div class="split-fields">
      <div class="stack">
        <label class="field"><span>安排名称</span><input v-model.trim="title" required></label>
        <div class="form-grid">
          <label class="field"><span>桌号</span><input v-model.trim="desk" required></label>
          <label class="field"><span>负责人</span><input v-model.trim="owner" required></label>
          <label class="field"><span>开始营业日</span><input type="date" v-model="from" required></label>
          <label class="field"><span>截止营业日</span><input type="date" v-model="to" :min="from"></label>
          <label class="field"><span>上岗时间</span><input type="time" v-model="starts"></label>
          <label class="field"><span>交班时间</span><input type="time" v-model="ends"></label>
          <label class="field"><span>优先级</span><input type="number" v-model.number="priority" required></label>
          <label class="row-tight"><input v-model="fallback" type="checkbox">缺号查原档</label>
        </div>
        <p class="gloss">时段按柜组当地时间，交班时刻归下一班。多项安排同时生效时，优先级高的先选。</p>
        <label class="field"><span>安排说明</span><textarea v-model.trim="note" rows="2"></textarea></label>
        <label class="field" v-if="plan"><span>修改事由</span><input v-model.trim="description"></label>
      </div>
      <div class="stack">
        <h3>启用岗位</h3>
        <div class="surface">
          <div class="body-line wrap" v-for="(jobs,k) in options?.assignments" :key="k">
            <strong>{{subjects[k]}}</strong>
            <div class="actions">
              <label class="row-tight" v-for="job in jobs" :key="job">
                <input type="checkbox" :value="k+'/'+job" v-model="selected">{{channels[job]}}
              </label>
            </div>
          </div>
        </div>
        <h3>试用范围</h3>
        <div class="form-grid">
          <label class="field"><span>资料</span><select v-model="family">
            <option v-for="(name,k) in subjects" :key="k" :value="k">{{name}}</option>
          </select></label>
          <label class="field"><span>筛选项</span><select v-model="kind">
            <option v-for="(name,k) in criteria" :key="k" :value="k">{{name}}</option>
          </select></label>
        </div>
        <div class="row-tight wrap">
          <select aria-label="试用方式" v-model="action"><option value="include">仅限</option><option value="exclude">排除</option></select>
          <input class="grow" aria-label="候选范围" v-model.trim="term" placeholder="候选值以逗号分开" @keydown.enter.prevent="append">
          <button type="button" class="btn" @click="append"><Plus :size="15"/>加入</button>
        </div>
        <p class="gloss">同一项允许多个候选，同时填写多项时须全部符合。推广后只保留排除范围。</p>
        <div v-for="(r,i) in list" :key="i" class="row-between">
          <span>{{subjects[r.family]}}　{{r.disposition==='include'?'仅限':'排除'}} {{criteria[r.kind]}}　<strong>{{r.value}}</strong></span>
          <button class="btn-icon" type="button" :aria-label="'移除'+r.value" @click="list.splice(i,1)"><X :size="15"/></button>
        </div>
      </div>
    </div>
  </Modal>
</template>
