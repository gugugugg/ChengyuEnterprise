<script setup lang="ts">
import { ref } from 'vue'
import { ArrowRight, BookCheck, Copy, Send, Undo2 } from 'lucide-vue-next'
import { current, issue, bookName, progress, pageTypes, type Envelope } from '@/core/district'
import { stamp, numeric } from '@/core/format'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { online } from '@/core/station'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'

interface Seal extends Envelope {
  contents:{line_no:number; seq:number; ref:string; kind:string; day:string; state:string; reason?:string}[]
  proofs:{receipt:string; accepted_at:string; posted:number; held:number; duplicates:number}[]
}

const props=defineProps<{ code:string }>()
const emit=defineEmits<{close:[]; updated:[code:string]; inspect:[seq:number]}>()
const {data:packet,loading,error,refresh}=useRead<Seal>(()=>'pouches/'+props.code,current())
const {perform,working,reason}=useAction()
const hold=ref(false)
const defer=ref(false)
const selected=ref<number[]>([])
const keywords=ref('')
function transmit(action:string,message:string) {
  perform(async()=>{
    const result=await issue<Envelope>('pouches/'+props.code+'/'+action,{
      defer:defer.value,hold_receipt:hold.value,
      numbers:selected.value.length?selected.value:undefined,
    })
    const next=action==='duplicate'?result.id:props.code
    notify(message,next)
    selected.value=[]
    await refresh()
    emit('updated',next)
  },true)
}
</script>

<template>
  <Modal title="封签查验" :subtitle="code" size="lg" drawer :pending="working" :error="reason" @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="packet" class="stack">
        <div class="row-between wrap">
          <div class="row">
            <h2>{{bookName(packet.book)}}</h2>
            <StateTag :value="packet.state" :terms="progress" />
          </div>
          <span class="subtle">{{packet.actor}} · {{stamp(packet.created)}}</span>
        </div>
        <dl class="paper-band dark">
          <div><dt>本袋页数</dt><dd>{{numeric(packet.entries)}}</dd></div>
          <div><dt>最早页</dt><dd>{{numeric(packet.low_mark)}}</dd></div>
          <div><dt>最末页</dt><dd>{{numeric(packet.high_mark)}}</dd></div>
          <div><dt>投递次数</dt><dd>{{packet.attempts}}</dd></div>
        </dl>
        <p v-if="packet.origin" class="attention-line">本袋为 {{packet.origin}} 的副件。</p>
        <div v-for="proof in packet.proofs" :key="proof.receipt" class="surface pad stack-tight">
          <div class="row-between wrap">
            <div class="row-tight"><BookCheck :size="17" class="accent" /><strong>{{proof.receipt}}</strong></div>
            <span class="gloss">{{stamp(proof.accepted_at)}}</span>
          </div>
          <p>入账 {{proof.posted}} 张　暂挂 {{proof.held}} 张　重复 {{proof.duplicates}} 张</p>
        </div>
        <div v-if="packet.state==='prepared'" class="option-group">
          <label class="option"><input type="checkbox" v-model="defer">地区收件后待登账</label>
          <label class="option"><input type="checkbox" v-model="hold">另行取回执</label>
        </div>
        <div class="row-between wrap">
          <h3>袋内名册</h3>
          <input type="search" v-model.trim="keywords" aria-label="筛选原单或页序" placeholder="筛选原单或页序">
        </div>
        <div class="grid-wrap sticky line">
          <table class="grid-table small">
            <thead><tr>
              <th v-if="packet.state==='sent'">副件</th>
              <th>页序</th><th>种类</th><th>业务号</th><th>营业日</th><th>状态</th><th>处理意见</th>
            </tr></thead>
            <tbody>
              <tr v-for="row of packet.contents.filter(r=>!keywords||r.ref.includes(keywords)||String(r.seq)===keywords)" :key="row.seq">
                <td v-if="packet.state==='sent'"><input type="checkbox" v-model="selected" :value="row.seq" :aria-label="'选择'+row.ref"></td>
                <td>{{row.seq}}</td><td class="nowrap">{{pageTypes[row.kind]}}</td>
                <td><button class="stub-number" @click="emit('inspect',row.seq)">{{row.ref}}</button></td>
                <td class="nowrap">{{row.day}}</td><td><StateTag :value="row.state" :terms="progress" /></td>
                <td>{{row.reason||'—'}}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <span v-if="!online" class="warning">当前离线</span>
      <button class="btn" @click="emit('close')">返回</button>
      <span class="grow" />
      <template v-if="packet?.state==='prepared'">
        <button class="btn" :disabled="working" @click="transmit('release','资料已退回待封装')">
          <Undo2 :size="15" />拆封
        </button>
        <button class="btn-primary" :disabled="working || !online" @click="transmit('send','封袋已送达')">
          <Send :size="15" />投递
        </button>
      </template>
      <template v-if="packet?.state==='sent'">
        <button class="btn" :disabled="working" @click="transmit('duplicate','已另封副件')">
          <Copy :size="15" />另封{{selected.length ? selected.length+'页' : '全袋'}}
        </button>
        <button class="btn" :disabled="working||!online" @click="transmit('post','已向地区要求入账')">通知登账</button>
        <button class="btn-primary" :disabled="working||!online" @click="transmit('ack','已查询中心回执')">
          取回执<ArrowRight :size="15" />
        </button>
      </template>
    </template>
  </Modal>
</template>
