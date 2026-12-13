<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { current, issue } from '@/core/district'
import { useList, useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { currency } from '@/core/station'
import { qty,money,stamp } from '@/core/format'
import { reviewStage,actions,type Review,type Decision,type Collection } from '@/core/merchandise'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import Decide from './Decide.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const path='range/reviews/'+props.id
const choice=ref('')
const sku=ref('')
const list=useList<Decision>(path,current(()=>({choice:choice.value,sku:sku.value})))
const sheet=computed(()=>list.data.value as unknown as Review|undefined)
const pending=useRead<Collection>(path+'/pending',current(),()=>sheet.value?.state==='issued')
const selected=shallowRef<Decision>()
const opinion=ref('')
const step=ref(0)
const {reason,working,perform}=useAction()
const names:Record<string,string>={submit:'提交月评单',approve:'批准月评单',reject:'退回调整',finish:'登记签收回单'}
function act(key:string,position=0){
  reason.value=''
  step.value=position
  opinion.value=key
}
async function update(){
  const state=sheet.value?.state
  selected.value=undefined
  if(state==='draft'&&choice.value)choice.value=''
  else await list.refresh()
  if(state==='issued'&&sheet.value?.state==='issued')pending.refresh()
  emit('changed')
}
function process(note:string){
  const key=opinion.value
  perform(async()=>{
    const updates=key==='finish'?{lines:[{position:step.value,receipt:note}]}:{note,approve:key==='approve'}
    const result=await issue<Review>(path+'/'+(key==='reject'?'approve':key),updates)
    notify(reviewStage[result.state][0],result.id)
    opinion.value=''
    update()
  },true)
}
function publish(){
  perform(async()=>{
    await issue(path+'/apply')
    notify('月评意见已执行',props.id)
    update()
  },true)
}
</script>

<template>
  <Modal :title="sheet?.title||'品类月评单'" size="xl" :subtitle="id" :error="opinion?'':reason" @close="emit('close')">
    <section class="stack">
      <template v-if="sheet">
        <header class="actions">
          <StateTag :value="sheet.state" :terms="reviewStage"/>
          <span>{{sheet.starts}} 至 {{sheet.ends}}　{{sheet.entries}} 品</span>
          <span class="subtle">经办人 {{sheet.author}} · {{stamp(sheet.created)}}</span>
          <span class="grow"/>
          <button class="btn-primary" v-if="sheet.state==='draft'" @click="act('submit')">提交月评单</button>
          <template v-if="sheet.state==='submitted'">
            <button class="btn" @click="act('reject')">退回调整</button>
            <button class="btn-primary" @click="act('approve')">批准月评单</button>
          </template>
          <button class="btn-primary" v-if="sheet.state==='approved'" :disabled="working" @click="publish">下达执行</button>
        </header>
        <p class="attention-line" v-if="sheet.note">{{sheet.approver||sheet.author}}　{{sheet.note}}</p>
        <div class="actions">
          <button class="btn btn-small" @click="choice='';sku=''">全部</button>
          <button v-for="(n,k) in sheet.statistics" :key="k" class="btn btn-small" :aria-pressed="choice===k"
            @click="choice=k;sku=''">{{actions[k]}} · {{n}}</button>
          <input aria-label="查看货号" v-model.trim.lazy="sku" placeholder="指定货号" size="13">
        </div>
        <details v-if="sheet.alerts.length">
          <summary>上会提醒 · {{sheet.alerts.length}} 条</summary>
          <p v-for="(r,i) in sheet.alerts" :key="i" class="subtle">{{r.sku}}　{{r.text}}</p>
        </details>
      </template>
      <RecordSet :source="list" compact>
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>商品</th><th>销售与库存</th><th>原建议</th><th>办理意见</th><th>生效日</th><th>执行情况</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.position">
              <td><strong>{{r.data.name}}</strong><p class="subtle">{{r.sku}} · {{r.data.group}} · {{r.score}} 分</p></td>
              <td>{{money(r.data.net,currency)}}<p class="subtle">可售 {{qty(r.data.available_milli)}} {{r.data.unit}}</p></td>
              <td>{{actions[r.suggested]}}<p class="subtle">{{r.reason}}</p></td>
              <td><button class="btn-link" @click="selected=r">{{r.action_name}} · {{sheet?.state==='draft'?'修改':'详情'}}</button>
                <p v-if="r.remarks" class="subtle">{{r.remarks}}</p></td>
              <td>{{r.start_date}}</td>
              <td>
                <template v-if="r.result">
                  <span v-if="r.result.receipt">{{r.result.recipient}} · {{r.result.receipt}}</span>
                  <span v-else-if="r.result.state==='pending'">待 {{r.result.recipient}} 签收</span>
                  <span v-else-if="r.result.fixture">{{r.result.fixture}} · {{r.result.face}} 面</span>
                  <span v-else-if="r.result.listed!=null">{{r.result.listed?'已恢复':'退市'}} {{r.result.closed?.join('、')}}</span>
                  <span v-else>{{r.result.rate||'已保留'}}</span>
                </template>
                <span v-else>待执行</span>
              </td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <AsyncState v-if="sheet?.state==='issued'" :loading="pending.loading.value" :error="pending.error.value" @retry="pending.refresh">
        <template v-if="pending.data.value">
          <h3>交接签收 · 余 {{pending.data.value.pending}} 项</h3>
          <section v-for="(rows,owner) in pending.data.value.groups" :key="owner" class="surface pad stack">
            <strong>{{owner}}</strong>
            <div class="actions" v-for="r in rows" :key="r.position">
              <span>{{r.sku}}　{{r.name}} · {{actions[r.choice]}}</span>
              <span class="grow subtle">{{r.reference}}　{{r.required?'需 '+r.required+' 面':''}}</span>
              <button class="btn btn-small" @click="act('finish',r.position)">签收</button>
            </div>
          </section>
          <div v-if="!pending.data.value.pending" class="actions">
            <span class="grow subtle">无需转交其他岗位，填写门店收讫记录。</span>
            <button class="btn" @click="act('finish',1)">门店收讫</button>
          </div>
        </template>
      </AsyncState>
    </section>
  </Modal>
  <OfficeNote v-if="opinion" :title="names[opinion]" :subtitle="id+(step?' · 第 '+step+' 项':'')" :error="reason" :pending="working"
    :prompt="opinion==='finish'?'回单号或办理结果':'办理意见'" @close="opinion=''" @save="process"/>
  <Decide v-if="selected" :path :entry="selected" :editable="sheet?.state==='draft'" @close="selected=undefined" @saved="update"/>
</template>

<style scoped>
summary { cursor:pointer; color:var(--copper-dark) }
details p { margin-top:6px }
</style>
