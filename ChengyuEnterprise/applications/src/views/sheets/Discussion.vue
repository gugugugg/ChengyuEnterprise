<script setup lang="ts">
import { ref } from 'vue'
import { issue,current } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { questions,type Question } from '@/core/workbooks'
import { stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];open:[q:Question]}>()
const url='forms/questions/'+props.id
const {data,error,loading,refresh}=useRead<Question>(url,current())
const {perform,working,reason}=useAction()
const answer=ref('')
const action=ref('reply')
function send() {
  perform(async()=>{
    const q=await issue<Question>(url+'/reply',{action:action.value,answer:answer.value})
    notify(questions[q.state][0],q.caption)
    emit('changed')
    emit('close')
  },true)
}
</script>

<template>
  <Modal title="编审往来" :subtitle="id" size="md" submit="提交意见" :pending="working" :error="reason"
    :disabled="!data" @close="emit('close')" @submit="send">
    <AsyncState :loading :error @retry="refresh">
      <div v-if="data" class="stack">
        <div class="actions">
          <StateTag :value="data.state" :terms="questions"/>
          <button type="button" class="btn-link" @click="emit('open',data)">{{data.issue}}</button>
        </div>
        <b>{{data.caption}}</b>
        <p>{{data.subject}}</p>
        <p class="subtle">{{data.raised_by}}　{{stamp(data.raised_at)}}</p>
        <article v-for="r in data.thread" :key="r.seq" class="reply">
          <small>{{r.author}}　{{stamp(r.happened)}}　{{questions[r.state]?.[0]}}</small>
          <p>{{r.response}}</p>
        </article>
        <label class="field"><span>处理</span>
          <select v-model="action">
            <option value="reply">补充回复</option>
            <option v-if="data.state==='resolved'" value="reopen">重新提问</option>
            <option v-else value="resolve">核对办结</option>
          </select>
        </label>
        <label class="field"><span>意见</span><textarea v-model.trim="answer" required rows="3" autofocus/></label>
      </div>
    </AsyncState>
  </Modal>
</template>

<style scoped>
.reply { padding: 10px 12px; background: var(--light); border-left: 3px solid var(--field) }
.reply p { margin-top: 6px; white-space: pre-line }
</style>
