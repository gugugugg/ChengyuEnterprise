<script setup lang="ts">
import { ref } from 'vue'
import { current, issue } from '@/core/district'
import { stages, type DeskStatus } from '@/core/editions'
import { subjects } from '@/core/register'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { useJump } from '@/core/params'
import { stamp, numeric } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{desk:string;family:string}>()
const emit=defineEmits<{close:[];changed:[];pack:[key:string];order:[];cards:[]}>()
const keys={desk:props.desk,family:props.family}
const {data,error,loading,refresh}=useRead<DeskStatus>('editions/status',current(keys))
const {working,reason,perform}=useAction()
const retiring=ref(false)
const jump=useJump()
function send(id:string){
  perform(async()=>{
    await issue('editions/receipts/'+id+'/send')
    notify('回单已投递',id)
    emit('changed')
    await refresh()
  },true)
}
function retire(){
  perform(async()=>{
    await issue('editions/desks/retire',keys)
    notify('已停用领册',props.desk+' · '+subjects[props.family])
    retiring.value=false
    emit('changed')
    await refresh()
  },true)
}
</script>

<template>
  <Modal :title="data?.title||'柜组领用'" :subtitle="desk+' · '+subjects[family]" size="lg" drawer
    :pending="working" :error="reason" @close="emit('close')">
    <AsyncState :error="error" :loading="loading&&!data" @retry="refresh">
      <div class="stack" v-if="data">
        <div class="row-between wrap">
          <StateTag :value="data.state" :terms="stages"/>
          <span>{{data.operator}}　{{stamp(data.activated)}} 登记</span>
        </div>
        <dl class="paper-band dark">
          <div><dt>在柜主档</dt><dd>{{numeric(data.stock.objects)}}</dd></div>
          <div><dt>各版合计</dt><dd>{{numeric(data.stock.editions)}}</dd></div>
          <div><dt>对照号</dt><dd>{{numeric(data.tokens)}}</dd></div>
          <div><dt>待投回单</dt><dd>{{data.receipts.length}}</dd></div>
        </dl>
        <div class="surface grid-wrap">
          <table class="grid-table">
            <thead><tr><th>登记簿</th><th>至流水</th><th>上次资料</th><th>办理时间</th></tr></thead>
            <tbody>
              <tr>
                <td>本柜装订</td><td>{{data.last_release}}</td>
                <td><button v-if="data.last_packet" class="stub-number" @click="emit('pack',data.last_packet)">{{data.last_packet}}</button></td>
                <td>{{stamp(data.installed)}}</td>
              </tr>
              <tr v-if="data.central">
                <td>中心签收</td><td>{{data.central.confirmed_no}}</td><td>{{data.central.last_packet||'—'}}</td>
                <td>{{stamp(data.central.last_ack)}}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="gloss" v-if="data.central">中心待领 {{numeric(data.central.updates.reduce((n,r)=>n+r.entries,0))}} 项，待回执 {{data.central.pending.length}} 包。</p>
        <article v-for="r in data.receipts" :key="r.id" class="surface">
          <div class="section-heading">
            <h3>{{r.id}} · {{stages[r.decision]?.[0]}}</h3>
            <button class="btn" :disabled="working" @click="send(r.id)">投递回单</button>
          </div>
          <div class="body-line">
            <button class="stub-number" @click="emit('pack',r.pack)">{{r.pack}}</button>
            <span>{{r.signed_by}}　{{stamp(r.signed_at)}}</span>
          </div>
        </article>
        <div class="row-tight wrap" v-if="data.state==='active'">
          <button class="btn-link" @click="retiring=!retiring">{{retiring?'保留领用':'停用领册'}}</button>
          <button class="btn-danger" v-if="retiring" :disabled="working" @click="retire">确认停用本桌{{subjects[family]}}领册</button>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="emit('order')">领取资料</button>
      <button class="btn" @click="emit('cards')">在柜资料</button>
      <button class="btn-primary" @click="jump.move('/hq/pilots',keys)">分柜启用</button>
    </template>
  </Modal>
</template>
