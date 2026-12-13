<script setup lang="ts">
import { ref, watch } from 'vue'
import { useAction } from '@/core/notices'
import { issue } from '@/core/district'
import { columns, numberTypes, subjects, separate, type Resolved } from '@/core/register'
import Modal from '@/shared/Modal.vue'
import SlipData from '@/shared/SlipData.vue'

const props=defineProps<{initial:string;family:string;day:string;channel:string}>()
defineEmits<{close:[];open:[id:number]}>()
const codes=ref(props.initial)
const channel=ref(props.channel)
const day=ref(props.day)
const result=ref<Record<string,Resolved|null>>()
const {reason,working,perform}=useAction()
watch([codes,channel,day],()=>{result.value=undefined})
function check() {
  perform(async()=>{
    result.value=await issue<Record<string,Resolved|null>>('register/resolve',{
      family:props.family,as_of:day.value,channel:channel.value||undefined,codes:separate(codes.value),
    })
  },true)
}
if(codes.value)check()
</script>

<template>
  <Modal title="按号实查" :subtitle="subjects[family]+' · 中心资料'" size="lg" submit="查询"
    :error="reason" :pending="working" @submit="check" @close="$emit('close')">
    <div class="stack">
      <div class="form-grid">
        <label class="field"><span>使用日</span><input type="date" v-model="day" required></label>
        <label class="field"><span>号码类别</span><select v-model="channel"><option value="">按号匹配</option>
          <option v-for="(name,k) in numberTypes" :key="k" :value="k">{{name}}</option>
        </select></label>
      </div>
      <label class="field"><span>原始号码</span>
        <textarea rows="2" required v-model="codes" placeholder="按小票打印的号码输入，多个号码用换行分隔"></textarea>
      </label>
      <template v-if="result">
        <div v-for="(r,code) in result" :key="code" class="surface">
          <header class="section-heading">
            <h3 class="mono">{{code}}</h3>
            <button v-if="r" type="button" class="stub-number" @click="$emit('open',r.object_id)">{{r.local_no}} · 第 {{r.revision}} 版</button>
            <span class="gloss" v-else>当日无匹配</span>
          </header>
          <template v-if="r">
            <div class="body-line"><strong>{{r.body.name}}</strong>
              <span>{{numberTypes[r.channel]||r.channel}}　× {{r.factor}}　{{r.starts}} 至 {{r.ends||'长期'}}</span>
            </div>
            <details class="record"><summary>当日资料</summary><SlipData :data="r.body" :fields="columns"/></details>
          </template>
        </div>
      </template>
    </div>
  </Modal>
</template>
