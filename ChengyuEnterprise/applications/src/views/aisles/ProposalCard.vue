<script setup lang="ts">
import { ref } from 'vue'
import { current, issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { notify,useAction } from '@/core/notices'
import { currency } from '@/core/station'
import { money } from '@/core/format'
import { proposals,type Fixture,type Proposal,type Change } from '@/core/aisles'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import ImpactReport from './ImpactReport.vue'

const props=defineProps<{id:string;fixtures:Fixture[]}>()
const emit=defineEmits<{close:[];changed:[]}>()
const path='floor/proposals/'+props.id
const {data,loading,error,refresh}=useRead<Proposal>(path,current())
const {working,reason,perform}=useAction()
const form=ref<Change>()
const decision=ref('')
const effective=ref('')
function edit(r:Change){
  form.value={...r}
  effective.value=data.value!.effective
  reason.value=''
}
function save(action:string,payload:object={}){
  perform(async()=>{
    data.value=await issue<Proposal>(path+'/'+action,payload)
    form.value=undefined
    decision.value=''
    notify('调架单已更新',proposals[data.value.stage][0])
    emit('changed')
  },true)
}
function ready(){
  refresh()
  emit('changed')
}
</script>

<template>
  <Modal :title="data?.title||'调架单'" :subtitle="id" size="xl" :error="form||decision?'':reason" @close="emit('close')">
    <AsyncState :loading :error @retry="refresh">
      <section v-if="data" class="stack">
        <div class="actions">
          <StateTag :terms="proposals" :value="data.stage"/>
          <strong>{{data.effective}} 起{{data.conditions.through?' 至 '+data.conditions.through:''}}</strong>
          <span class="subtle">{{data.conditions.extra?'保留原位 · 加点':'移位'}} · 经办人 {{data.author}}</span>
          <span class="grow"/>
          <button v-if="data.stage==='draft'" class="btn-primary" :disabled="working" @click="save('submit')">提交调架单</button>
          <template v-if="data.stage==='submitted'">
            <button class="btn" @click="decision='return'">退回</button>
            <button class="btn-primary" @click="decision='approve'">签发</button>
          </template>
        </div>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr>
              <th>商品</th><th>原货位</th><th>目的货架</th><th>陈列</th><th>关联商品</th>
              <th class="num">参考毛利</th><th>调整依据</th><th>处理</th>
            </tr></thead>
            <tbody><tr v-for="r in data.items" :key="r.position">
              <td>{{r.name}}<p class="subtle">{{r.sku}}</p></td>
              <td>{{r.original}}</td><td>{{r.destination}} {{r.proposed_name}}</td>
              <td>{{r.face}} 面 × {{r.depth}}</td>
              <td>{{r.pair_name||'—'}}</td><td class="num">{{money(r.expected,currency)}}</td>
              <td class="rationale">{{r.reason}}<p class="subtle">{{r.notes}}</p></td>
              <td>
                <button class="btn-link" v-if="data.stage==='draft'" @click="edit(r)">{{r.active?'调整':'恢复'}}</button>
                <span v-else>{{r.active?r.result||'采用':'未采用'}}</span>
              </td>
            </tr></tbody>
          </table>
        </div>
        <p class="attention-line warn" v-for="(s,i) in data.issues" :key="i">第 {{s.position}} 项 · {{s.sku}}　{{s.message}}</p>
        <p v-if="data.comments" class="attention-line">{{data.signer}}　{{data.comments}}</p>
        <ImpactReport v-if="['confirmed','completed'].includes(data.stage)" :plan="data" @done="ready"/>
      </section>
    </AsyncState>
  </Modal>
  <OfficeNote v-if="decision" :title="decision==='approve'?'签发调架单':'退回调架单'" :subtitle="id" :pending="working" :error="reason"
    @close="decision=''" @save="save(decision,{comment:$event})"/>
  <Modal v-if="form" :title="form.name" :subtitle="form.sku+' · 第 '+form.position+' 项'" submit="保存意向" :pending="working"
    :error="reason" @close="form=undefined" @submit="save('edit',{lines:[form],effective})">
    <div class="form-grid">
      <label class="field"><span>整单生效日</span><input type="date" v-model="effective" required></label>
      <label class="field"><span>拟调至</span><select v-model="form.destination" required>
        <option v-for="s in fixtures" :key="s.code" :value="s.code">{{s.code}} {{s.name}}</option>
      </select></label>
      <label class="field"><span>排面</span><input type="number" min="1" v-model="form.face" required></label>
      <label class="field"><span>进深</span><input type="number" min="1" v-model="form.depth" required></label>
      <label class="field"><span>优先次序</span><input type="number" min="1" v-model="form.priority" required></label>
      <label class="row-tight"><input type="checkbox" :true-value="1" :false-value="0" v-model="form.active">采用本项</label>
      <label class="field span-all"><span>调整意见</span><textarea v-model="form.notes" rows="3"/></label>
    </div>
  </Modal>
</template>

<style scoped>
.rationale { min-width:11em; max-width:18em; white-space:normal }
</style>
