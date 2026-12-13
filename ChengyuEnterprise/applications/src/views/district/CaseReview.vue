<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowRight, SearchCheck } from 'lucide-vue-next'
import { useList, useRead } from '@/core/lists'
import { current, issue } from '@/core/district'
import { compared, type CaseFile, type Check, type Comparison, type IndexRow } from '@/core/proof'
import { useRows } from '@/core/slice'
import { stamp } from '@/core/format'
import { useAction, notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import Pager from '@/shared/Pager.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Once from './Once.vue'

const props=defineProps<{ doc:CaseFile }>()
const emit=defineEmits<{ close:[]; saved:[]; go:[] }>()
const choices=useList<IndexRow>('balance',current({run_id:props.doc.run_id}),{size:100})
const book=ref('')
const note=ref('')
const line=ref<Comparison>()
const others=computed(()=>choices.items.value.filter(i=>i.id!==props.doc.series))
const path='settlement-cases/'+props.doc.id+'/recheck'
const {data,loading,error,refresh}=useRead<Check>(path,current(()=>({comparison:book.value})),()=>!!book.value)
const {page,size,count,portion}=useRows(()=>data.value?.items||[],15)
const {perform,working,reason}=useAction()
const submit=computed(()=>data.value?.unresolved?'退回经办':'确认复查')
watch(others,items=>{if(!book.value && items.length)book.value=items[0].id})
function apply() {
  perform(async()=>{
    const result=await issue<CaseFile>(path,{comparison:book.value,memo:note.value||'按会核底稿复查'})
    notify(result.state==='checked'?'已登记复查结果':'仍有差异，已退回经办',result.id)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal title="复查差异单" :subtitle="doc.id" size="lg" :pending="working" :error="reason"
    :submit="submit" :disabled="!data||loading" @close="emit('close')" @submit="apply">
    <div class="stack">
      <label class="field">
        <span>复查依据</span>
        <select v-model="book" required>
          <option value="">选择同次交接的另一册底稿</option>
          <option v-for="row of others" :value="row.id" :key="row.id">{{row.id}} · {{row.heading}} · {{stamp(row.began)}}</option>
        </select>
      </label>
      <AsyncState :loading="choices.loading.value||loading" :error="choices.error.value||error"
        :empty="!others.length" label="本次交接还没有另一册底稿" @retry="refresh">
        <div class="attention-line row-tight" :class="{warn:data?.unresolved}">
          <SearchCheck :size="17" />本单 {{count}} 项，复查仍有差异 {{data?.unresolved}} 项
        </div>
        <div class="grid-wrap line">
          <table class="grid-table small">
            <thead><tr><th>核对项</th><th>原次</th><th></th><th>复查结果</th><th>进展</th></tr></thead>
            <tbody>
              <tr v-for="(entry,i) of portion" :key="i">
                <td>
                  <button class="stub-number" type="button" @click="line=entry.prior">{{entry.key}}</button>
                  <span class="aux">{{entry.prior.summary}}</span>
                </td>
                <td><StateTag :value="entry.before" :terms="compared"/></td>
                <td><ArrowRight :size="14"/></td>
                <td>
                  <button type="button" v-if="entry.current" @click="line=entry.current">
                    <StateTag :value="entry.after" :terms="compared"/>
                  </button>
                  <StateTag v-else :value="entry.after" :terms="compared"/>
                </td>
                <td :class="entry.settled?'success':'warning'">{{entry.settled?'已消差':'待办理'}}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <Pager v-if="count>size" :total="count" v-model="page" v-model:size="size" compact />
        <label class="field"><span>复查说明</span><textarea v-model.trim="note" rows="2" /></label>
      </AsyncState>
    </div>
    <template #leading><button type="button" class="btn-link" @click="emit('go')">查看原次底稿</button></template>
  </Modal>
  <Once v-if="line" :sheet="line.sheet" :n="line.position" @close="line=undefined" @convert="line=undefined" />
</template>
