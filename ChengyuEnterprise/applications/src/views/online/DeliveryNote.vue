<script setup lang="ts">
import { ref,watch } from 'vue'
import { doc,post } from '@/core/rpc'
import { useList,useRead } from '@/core/lists'
import { type NoteInfo,type Area,noteStates,stopStates } from '@/core/delivery'
import { command,webPath } from '@/core/commerce'
import { qty,stamp,money } from '@/core/format'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Ask from '@/shared/Ask.vue'

const props=defineProps<{id:string;store:string}>()
const emit=defineEmits<{changed:[];trip:[id:string];close:[]}>()
const path=doc('delivery/notes',props.id)
const params={store_id:props.store}
const {data:r,loading,error,refresh}=useRead<NoteInfo>(path,params)
const options=useList<Area>('delivery/areas',params,{size:100})
const {working,perform,reason}=useAction()
const modal=ref('')
const area=ref('')
const date=ref('')
const opens=ref('')
const shuts=ref('')
const dwell=ref(0)
const priority=ref(0)
const memo=ref('')
watch(r,s=>{
  if (!s) return
  area.value=s.area||''
  date.value=s.promised
  opens.value=s.opens
  shuts.value=s.shuts
  dwell.value=s.service_minutes
  priority.value=s.priority
  memo.value=s.remark
})
function choose() {
  const found=options.items.value.find(v=>v.id===area.value)
  if (found) dwell.value=found.dwell
}
async function submit(action:string,fields:object) {
  r.value=await post<NoteInfo>(path+'/'+action,{...command(props.store),...fields})
  notify('配送单已更新',props.id)
  emit('changed')
  modal.value=''
}
function change() {
  perform(()=>submit('locate',{
    area:area.value||undefined,promised:date.value,opens:opens.value,shuts:shuts.value,
    service_minutes:dwell.value,priority:priority.value,remark:memo.value,
  }),true)
}
</script>

<template>
  <Modal title="配送单" :subtitle="id" size="lg" @close="$emit('close')">
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between">
          <div class="row-tight">
            <StateTag :value="r.status" :terms="noteStates"/>
            <DocRef :code="r.tracking" label="运单号"/>
          </div>
          <RouterLink :to="{path:webPath(),query:{id:r.order_id,store}}" class="btn-link">{{ r.order_id }}</RouterLink>
        </div>
        <div class="notch row-between">
          <strong>{{ r.recipient }}　{{ r.receiver_phone }}</strong><span>{{ r.address }}</span>
        </div>
        <dl class="detail-grid three">
          <div><dt>约定送达</dt><dd>{{ r.promised }}　{{ r.opens }}–{{ r.shuts }}</dd></div>
          <div><dt>配送区</dt><dd>{{ r.area_name||'待核区域' }}</dd></div>
          <div><dt>服务时长</dt><dd>{{ r.service_minutes }} 分钟</dd></div>
          <div><dt>箱数 / 重量</dt><dd>{{ r.crates }} 箱 · {{ qty(r.weight_grams) }} kg</dd></div>
          <div><dt>冷藏 / 冷冻（kg）</dt><dd>{{ qty(r.cold) }} / {{ qty(r.frozen) }}</dd></div>
          <div><dt>运费</dt><dd>{{ money(r.fee,r.currency,true) }}</dd></div>
        </dl>
        <p v-if="r.remark">{{ r.remark }}</p>
        <div v-for="visit in r.visits" :key="visit.id" class="row-between wrap">
          <DocRef :code="visit.round_id" link @open="$emit('trip',visit.round_id)"/>
          <span>{{ stamp(visit.planned_in) }} 预计到达</span>
          <StateTag :value="visit.status" :terms="stopStates"/>
        </div>
        <div v-for="entry in r.proofs" :key="entry.id" class="row-between wrap">
          <span>签收人 {{ entry.recipient }} · {{ entry.relation }}</span><strong>{{ entry.crates }} 箱</strong><span>{{ stamp(entry.occurred) }}</span>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn-link" v-if="r?.status==='held'" @click="modal='release'">恢复发运</button>
      <button class="btn-link" v-else-if="r&&!r.route_id&&['ready','waiting'].includes(r.status)" @click="modal='hold'">暂缓发运</button>
      <span class="grow"/>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button class="btn-primary" v-if="r&&['ready','waiting','scheduled'].includes(r.status)" @click="modal='locate'">核定区域与预约</button>
    </template>
  </Modal>
  <Ask v-if="modal==='hold'||modal==='release'" :title="modal==='hold'?'暂缓发运':'恢复发运'" submit="确认"
    memo="原因" :operation="text=>submit(modal,{reason:text})" @close="modal=''"/>
  <Modal v-if="modal==='locate'" title="核定区域与预约" :subtitle="r?.address" submit="确认更新" :pending="working" :error="reason"
    @close="modal=''" @submit="change">
    <div class="form-grid">
      <label class="field span-all">配送区
        <select v-model="area" @change="choose">
          <option value="">按地址识别</option>
          <option v-for="a in options.items.value" :key="a.id" :value="a.id">{{ a.title }} · {{ a.point }} · {{ a.hub_km }} km</option>
        </select>
      </label>
      <label class="field">预约日<input type="date" v-model="date" required></label>
      <label class="field">优先级<input type="number" min="0" v-model="priority" required></label>
      <label class="field">开始时间<input type="time" v-model="opens" required></label>
      <label class="field">结束时间<input type="time" v-model="shuts" required></label>
      <label class="field">服务时长（分钟）<input type="number" min="1" v-model="dwell" required></label>
      <label class="field">交接备注<input v-model.trim="memo"></label>
    </div>
  </Modal>
</template>
