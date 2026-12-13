<script setup lang="ts">
import { computed, ref } from 'vue'
import { Archive, BookDown, BookUp, LockKeyhole, Plus } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { shiftDays, stamp } from '@/core/format'
import { today } from '@/core/station'
import { directions, type Box, type Cabinet, type Custody, type Roll } from '@/core/film'
import { useList, useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { useJump } from '@/core/params'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'

const props=defineProps<{film:Roll}>()
const emit=defineEmits<{close:[];refresh:[]}>()
const path='films/'+props.film.id
const jump=useJump()
const {data,loading,error,refresh}=useRead<Custody>(path+'/custody',current())
const boxes=useList<Cabinet>('film-boxes',current(),{size:200})
const box=ref('')
const slot=ref(0)
const {data:cabinet}=useRead<Box>(()=>'film-boxes/'+box.value,current(),()=>!!box.value)
const borrowed=computed(()=>data.value?.tickets.find(t=>!t.returned))
const action=ref('')
const ticket=ref('')
const borrower=ref('')
const receiving=ref('')
const date=ref(shiftDays(today.value,7))
const condition=ref('完好')
const docket=ref('')
const {perform,working,reason}=useAction()
const labels:Record<string,string>={
  remove:'移出资料柜',lend:'整卷外借',return:'验还入柜',extend:'续借',hold:'加封通知',release:'解除通知',
}
function start(kind:string,id='') {
  action.value=kind
  ticket.value=id
  reason.value=''
  date.value=kind==='hold'?'':shiftDays(kind==='extend'?borrowed.value?.due||today.value:today.value,7)
}
function save(memo:string) {
  perform(async()=>{
    const task=action.value
    if (!task) await issue(path+'/file',{box:box.value,slot:slot.value||undefined})
    if (task==='remove') await issue(path+'/remove',{memo})
    if (task==='lend') await issue(path+'/lend',{borrower:borrower.value,receiving:receiving.value,purpose:memo,due:date.value})
    if (task==='extend') await issue('film-leaves/'+ticket.value+'/extend',{memo,due:date.value})
    if (task==='return') await issue('film-leaves/'+ticket.value+'/return',{condition:condition.value,comments:memo})
    if (task==='hold') await issue(path+'/hold',{docket:docket.value,until:date.value||undefined,reason:memo})
    if (task==='release') await issue('film-holds/'+ticket.value+'/release',{memo})
    notify((labels[task]||'入柜')+'已登记',props.film.id)
    action.value=box.value=''
    slot.value=0
    await Promise.all([refresh(),boxes.refresh()])
    emit('refresh')
  },true)
}
</script>

<template>
  <Modal title="移交保管" :subtitle="film.id+' · '+film.label" size="lg" :pending="working"
    :error="action?'':reason" @close="emit('close')">
    <AsyncState :loading="loading&&!data" :error="error" @retry="refresh">
      <div class="stack" v-if="data">
        <div class="surface">
          <div class="section-heading">
            <h3 class="row-tight"><Archive :size="18"/>{{data.box?data.box.title+' · 第 '+data.slot+' 格':'等待入柜'}}</h3>
            <button class="btn-link" @click="jump.move('/hq/boxroom',{box:data.box?.id})">资料柜登记</button>
          </div>
          <div v-if="data.box" class="body-line">
            <span>{{data.box.location}} · {{data.box.custodian}}</span>
            <div class="actions" v-if="!borrowed">
              <button class="btn-link" @click="start('remove')">移出</button>
              <button class="btn btn-small" @click="start('lend')"><BookUp :size="14"/>外借</button>
            </div>
          </div>
          <div v-if="borrowed" class="body-line">
            <div>{{borrowed.borrower}}　{{borrowed.purpose}}<span class="aux">应还 {{borrowed.due}}</span></div>
            <div class="actions">
              <button class="btn-link" @click="start('extend',borrowed.id)">续借</button>
              <button class="btn-primary btn-small" @click="start('return',borrowed.id)"><BookDown :size="14"/>验还</button>
            </div>
          </div>
          <div class="tools" v-else-if="boxes.total.value">
            <select v-model="box" @change="slot=0" aria-label="目标资料柜">
              <option value="">选择资料柜</option>
              <option v-for="r in boxes.items.value" :key="r.id" :value="r.id" :disabled="r.available===0">{{r.title}} · 余 {{r.available}} 格</option>
            </select>
            <select v-model="slot" aria-label="入柜格位">
              <option :value="0">首个空位</option>
              <option v-for="n in cabinet?.positions" :key="n" :value="n">第 {{n}} 格</option>
            </select>
            <button class="btn-primary" :disabled="!box||working" @click="save('')">{{data.box?'移柜':'上架'}}</button>
          </div>
          <div v-else class="paper-control">
            <span class="gloss">本店尚未登记资料柜。</span>
            <button class="btn-link" @click="jump.move('/hq/boxroom',{setup:'1',roll:film.id})"><Plus :size="14"/>登记新柜</button>
          </div>
        </div>
        <div class="surface">
          <div class="section-heading">
            <h3 class="row-tight"><LockKeyhole :size="16"/>保管期末　{{data.hold_until||'未指定'}}</h3>
            <button class="btn btn-small" @click="start('hold')">加封通知</button>
          </div>
          <div class="body-line" v-for="r of data.holds" :key="r.id">
            <div>{{r.reason}}　{{r.docket}}<span class="aux">{{r.issued_by}} · {{stamp(r.raised)}}</span></div>
            <span>{{r.extended_to||'另行通知'}}</span>
            <span v-if="r.released" class="gloss">{{stamp(r.released)}} 已解除</span>
            <button v-else class="btn-link" @click="start('release',r.id)">解除</button>
          </div>
        </div>
        <div class="grid-wrap" v-if="data.custody.length">
          <table class="grid-table">
            <thead><tr><th>办理</th><th>原位</th><th>现位</th><th>经办</th></tr></thead>
            <tbody>
              <tr v-for="r in data.custody" :key="r.id">
                <td>{{directions[r.action]||r.action}}<span class="aux nowrap">{{stamp(r.happened)}}</span></td>
                <td>{{r.before_box?r.before_box+' / '+r.before_slot:'—'}}</td>
                <td>{{r.after_box?r.after_box+' / '+r.after_slot:'—'}}</td><td>{{r.custodian}}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <OfficeNote v-if="action" :title="labels[action]" :subtitle="film.id" :pending="working" :error="reason"
      :prompt="action==='lend'?'借用事由':'办理说明'" @close="action='';reason=''" @save="save">
      <div v-if="action==='lend'" class="form-grid">
        <label class="field"><span>借卷人</span><input v-model.trim="borrower" required></label>
        <label class="field"><span>领用部门</span><input v-model.trim="receiving"></label>
      </div>
      <label class="field" v-if="['lend','extend'].includes(action)">
        <span>应还日期</span><input v-model="date" type="date" required>
      </label>
      <label class="field" v-if="action==='return'"><span>验还情况</span><input v-model.trim="condition" required></label>
      <template v-if="action==='hold'">
        <label class="field"><span>关联单据</span><input v-model.trim="docket"></label>
        <label class="field"><span>封存至（可留空）</span><input v-model="date" type="date"></label>
      </template>
    </OfficeNote>
  </Modal>
</template>
