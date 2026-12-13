<script setup lang="ts">
import { ref } from 'vue'
import { current, issue } from '@/core/district'
import { type Folder, saveCopy, desks, fields } from '@/core/concourse'
import { currency } from '@/core/station'
import { money, numeric } from '@/core/format'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import SlipData from '@/shared/SlipData.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];open:[id:string];changed:[]}>()
const jump=useJump()
const path='mall/packages/'+props.id
const {data:r,error,loading,refresh}=useRead<Folder>(path,current())
const {perform,reason,working}=useAction()
const reply=ref<{status:string;reply:Record<string,unknown>[]}>()
function acknowledge(){
  perform(async()=>{
    const result=await issue<{status:string;reply:Record<string,unknown>[]}>(path+'/acknowledge')
    reply.value=result
    await refresh()
    notify('已生成回执',desks[result.status]?.[0]||result.status)
    emit('changed')
  },true)
}
</script>

<template>
  <Modal size="lg" drawer :title="r?.reference||'往来卷册'" :subtitle="id" :error="reason" :pending="working" @close="emit('close')">
    <AsyncState :error="error" :loading="loading&&!r" @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between">
          <div class="row-tight"><StateTag :terms="desks" :value="r.status"/>{{r.source_date}} · {{r.machine}}</div>
          <button class="btn-link" @click="refresh">刷新</button>
        </div>
        <dl class="paper-band">
          <div><dt>日报</dt><dd>{{r.sheets}} <span>件</span></dd></div>
          <div><dt>净额</dt><dd>{{money(r.net,currency,true)}}</dd></div>
          <div><dt>卷长</dt><dd>{{numeric(r.bytes)}} <span>字节</span></dd></div>
        </dl>
        <div v-for="s in r.items" :key="s.id" class="surface">
          <div class="section-heading">
            <h3>{{s.slot}}　{{s.reference}}</h3><StateTag :terms="desks" :value="s.approved||s.receiving||s.state"/>
          </div>
          <div class="body-line wrap">
            <span>第 {{s.generation}} 版　{{s.action==='void'?'撤销':'交接'}}　{{s.prior}}</span>
            <button v-if="s.arrival" class="stub-number" @click="emit('open',s.arrival)">{{s.arrival}}</button>
            <button v-if="s.internal||s.printed" class="stub-number" @click="jump.move('/hq/daily',{id:s.internal||s.printed})">{{s.internal||s.printed}}</button>
          </div>
        </div>
        <SlipData v-if="reply" :fields="{...fields,reply:'回执明细',received:'收件号',note:'回执意见',seq:'序号'}" :data="{reply:reply.reply}"/>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="perform(()=>saveCopy(path))">取回 DPB</button>
      <button v-if="r?.direction==='arrival'" class="btn-primary" @click="acknowledge">编制回执</button>
    </template>
  </Modal>
</template>
