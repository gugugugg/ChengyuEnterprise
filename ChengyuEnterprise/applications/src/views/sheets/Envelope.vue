<script setup lang="ts">
import { ref } from 'vue'
import { Download } from 'lucide-vue-next'
import { current,issue } from '@/core/district'
import { useJump } from '@/core/params'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { stamp,numeric } from '@/core/format'
import { delivery,address,download,type Receipt } from '@/core/workbooks'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];open:[id:string]}>()
const jump=useJump()
const path='forms/deliveries/'+props.id
const {data:r,error,loading,refresh}=useRead<Receipt>(path,current())
const {perform,working,reason}=useAction()
const recipient=ref('')
const desk=ref('')
const memo=ref('')
const action=ref('')
const titles:Record<string,string>={sign:'签回文件',return:'退回文件',forward:'转送副本'}
function get(){
  perform(async()=>{
    const mail=await issue<Receipt>(path+'/open')
    download(mail.attachment!)
    refresh()
    emit('changed')
  },true)
}
function remind(){
  perform(async()=>{
    await issue(path+'/remind')
    notify('已记催办',r.value?.recipient)
    refresh()
    emit('changed')
  },true)
}
function process(){
  perform(async()=>{
    if(action.value==='forward'){
      const res=await issue<Receipt>(path+'/forward',{recipient:recipient.value,desk:desk.value})
      emit('changed')
      notify('已转送',address(res))
      emit('open',res.id)
      return
    }
    const result=await issue<Receipt>(path+'/reply',{action:action.value,memo:memo.value})
    notify(delivery[result.state][0],result.subject)
    action.value=''
    refresh()
    emit('changed')
  },true)
}
</script>

<template>
  <Modal :title="r?.subject||'传阅单'" :subtitle="id" :pending="working" :error="action?'':reason" @close="emit('close')">
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="actions"><StateTag :terms="delivery" :value="r.state" dot/>
          <b>{{address(r)}}</b><span class="grow"/><span>{{r.period}}</span>
        </div>
        <div v-if="r.attachment" class="surface">
          <div class="paper-control">
            <div class="shrink">
              <b>{{r.attachment.filename}}</b>
              <p class="subtle">第 {{r.attachment.version}} 版　{{numeric(r.attachment.bytes)}} 字节 · {{numeric(r.attachment.rows)}} 行</p>
            </div>
            <button class="btn" :disabled="working" @click="get"><Download :size="15"/>{{r.first_read?'再次下载':'取件'}}</button>
          </div>
        </div>
        <dl class="stub-list">
          <dt>发件人</dt><dd>{{r.sender}} · {{stamp(r.dispatched)}}</dd>
          <dt>作业号</dt><dd><button class="btn-link" @click="jump.move('/hq/tasks',{id:r.task})">{{r.task}}</button></dd>
          <template v-if="r.issue">
            <dt>定稿单</dt><dd><button class="btn-link" @click="jump.move('/hq/books',{id:r.issue})">{{r.issue}}</button></dd>
          </template>
          <template v-if="r.forwarded">
            <dt>原传阅单</dt><dd><button class="btn-link" @click="emit('open',r.forwarded)">{{r.forwarded}}</button></dd>
          </template>
          <dt>签回期限</dt><dd>{{stamp(r.due_at)}}</dd>
          <dt>首次取件</dt><dd>{{stamp(r.first_read)}}</dd>
          <dt>催办记录</dt><dd>{{r.reminded}} 次　{{stamp(r.reminder)}}</dd>
          <template v-if="r.closed">
            <dt>经办人</dt><dd>{{r.handled_by}}　{{stamp(r.closed)}}</dd>
            <dt>签回意见</dt><dd>{{r.answer||'—'}}</dd>
          </template>
        </dl>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <button class="btn" @click="action='forward'">转送</button>
        <button v-if="!r.closed" class="btn" @click="remind" :disabled="working">催办</button>
        <span class="grow"/>
        <template v-if="!r.closed">
          <button class="btn" @click="action='return'">退回</button>
          <button class="btn-primary" @click="action='sign'">签收</button>
        </template>
        <button v-else class="btn-primary" @click="emit('close')">关闭</button>
      </template>
    </template>
  </Modal>
  <Modal v-if="action" :title="titles[action]" :subtitle="r?.subject" :pending="working"
    :error="reason" size="sm" submit="确认" @close="action=''" @submit="process">
    <div v-if="action==='forward'" class="stack">
      <label class="field"><span>收件人</span><input v-model.trim="recipient" required autofocus></label>
      <label class="field"><span>岗位</span><input v-model.trim="desk"></label>
    </div>
    <label v-else class="field"><span>{{action==='sign'?'签收意见':'退回原因'}}</span>
      <textarea v-model.trim="memo" :required="action==='return'" autofocus rows="3"/>
    </label>
  </Modal>
</template>
