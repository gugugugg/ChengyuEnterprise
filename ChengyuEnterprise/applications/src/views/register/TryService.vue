<script setup lang="ts">
import { ref, watch } from 'vue'
import { read, current } from '@/core/district'
import { subjects } from '@/core/register'
import { channels, criteria, phases, session, type Options, type Routing } from '@/core/pilots'
import { useRead } from '@/core/lists'
import { useAction } from '@/core/notices'
import { shop, today } from '@/core/station'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{initial:string}>()
defineEmits<{close:[];open:[id:string]}>()
const family=ref(props.initial||'item')
const channel=ref('')
const date=ref(today.value)
const time=ref('')
const fields=ref<Record<string,string>>({terminal:'01'})
const route=ref<Routing>()
const {data:options,error}=useRead<Options>('pilots/options',current())
const {working,perform,reason}=useAction()
watch([family,options],()=>{channel.value=options.value?.assignments[family.value]?.[0]||''})
watch([channel,date,time,fields],()=>{route.value=undefined},{deep:true})
function run(){
  perform(async()=>{
    route.value=await read<Routing>('pilot-routing',{
      ...fields.value,family:family.value,channel:channel.value,date:date.value,hour:time.value,
    })
  },true)
}
</script>

<template>
  <Modal title="预查岗位" :subtitle="shop.name" size="lg" :error="reason||error" :pending="working"
    submit="匹配柜组安排" @close="$emit('close')" @submit="run">
    <div class="stack">
      <div class="form-grid">
        <label class="field"><span>资料类别</span><select v-model="family">
          <option v-for="(title,key) in subjects" :key="key" :value="key">{{title}}</option>
        </select></label>
        <label class="field"><span>使用岗位</span><select v-model="channel" required>
          <option v-for="k in options?.assignments[family]" :key="k" :value="k">{{channels[k]}}</option>
        </select></label>
        <label class="field"><span>营业日</span><input type="date" v-model="date" required></label>
        <label class="field"><span>当地时刻（空为当前）</span><input type="time" v-model="time"></label>
        <label v-for="(title,k) in criteria" :key="k" class="field"><span>{{title}}</span><input v-model="fields[k]"></label>
      </div>
      <p class="gloss">按填写的条件匹配，排在最前的适用安排先办理。未匹配时仍由原柜办理。</p>
      <template v-if="route">
        <article v-for="r in route.items" :key="r.id" class="surface">
          <div class="section-heading">
            <button type="button" class="btn-link" @click="$emit('open',r.id)">{{r.name}} · {{r.desk}}</button>
            <StateTag :value="r.state" :terms="phases"/>
          </div>
          <div class="body-line"><span>优先级 {{r.priority}}　{{session(r)}}</span><strong>{{r.applies?'适用':'范围外'}}</strong></div>
          <p class="body-line wrap" v-if="r.rules.length">
            <span v-for="(rule,i) in r.rules" :key="i">{{subjects[rule.family]}} {{criteria[rule.kind]}} {{rule.disposition==='exclude'?'排除':'仅限'}} {{rule.value}}</span>
          </p>
        </article>
        <p v-if="!route.items.length">此时段无安排。</p>
      </template>
    </div>
  </Modal>
</template>
