<script setup lang="ts">
import { computed } from 'vue'
import { current } from '@/core/district'
import { columns, fieldText, type Delta } from '@/core/register'
import { actionLabels, conclusions, remedies, type Enquiry } from '@/core/pilots'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { currency } from '@/core/station'
import { stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import SlipData from '@/shared/SlipData.vue'
import StateTag from '@/shared/StateTag.vue'
import ChangeList from './ChangeList.vue'

const props=defineProps<{path:string;line:number}>()
defineEmits<{close:[];resolve:[position:number]}>()
const jump=useJump()
const {data:q,error,loading,refresh}=useRead<Enquiry>(props.path+'/questions/'+props.line,current())
const changed=computed<Delta>(()=>Object.fromEntries((q.value?.outstanding||[]).map(
  ([k,old,value])=>[k,{old,new:value}],
)))
</script>

<template>
  <Modal :title="q?.title||'差异核对'" :subtitle="'第 '+line+' 行 · '+(q?.local_no||'')" size="lg" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack" v-if="q">
        <div class="row-between">
          <div class="row-tight">
            <StateTag :terms="conclusions" :value="q.outcome"/>
            <span>{{q.field==='*'?'整项':columns[q.field]||q.field}}</span>
          </div>
          <div class="row-tight">
            <span>{{q.responsible}}</span><StateTag :value="q.resolution" :terms="remedies"/>
          </div>
        </div>
        <div class="split-fields">
          <div class="stack"><h3>点收时 · 原档</h3>
            <SlipData v-if="q.field==='*'&&q.source" :data="q.source as Record<string,unknown>" :fields="columns"/>
            <p v-else>{{fieldText(q.field,q.source,currency)}}</p>
          </div>
          <div class="stack"><h3>点收时 · 新册</h3>
            <SlipData v-if="q.field==='*'&&q.proposal" :data="q.proposal as Record<string,unknown>" :fields="columns"/>
            <p v-else>{{fieldText(q.field,q.proposal,currency)}}</p>
          </div>
        </div>
        <h3>当下仍有差异的栏目</h3>
        <ChangeList v-if="q.outstanding" :changes="changed" left="原档" right="新册"/>
        <p class="gloss" v-else>{{q.current.local?'':'原档未收录。'}}{{q.current.desk?'':'本柜未领用。'}}</p>
        <details v-if="q.current.local" class="record"><summary>当下原档</summary><SlipData :data="q.current.local" :fields="columns"/></details>
        <details v-if="q.current.desk" class="record"><summary>当下柜组</summary><SlipData :data="q.current.desk" :fields="columns"/></details>
        <article v-for="r in q.corrections" :key="r.id" class="surface">
          <div class="section-heading">
            <h3>{{actionLabels[r.remedy]}} · {{r.operator}}</h3><span>{{stamp(r.created_at)}}</span>
          </div>
          <div class="body-line">
            <span>{{r.description}}</span>
            <button v-if="r.reference&&r.remedy==='reissue'" class="stub-number"
              @click="jump.move('/hq/register',{id:r.reference})">{{r.reference}}</button>
            <span v-else>{{r.reference}}</span>
          </div>
        </article>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="refresh">重新核对</button>
      <button class="btn-primary" @click="$emit('resolve',line)">办理此行</button>
    </template>
  </Modal>
</template>
