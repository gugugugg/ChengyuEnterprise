<script setup lang="ts">
import { computed, ref } from 'vue'
import { current } from '@/core/district'
import { channels, conclusions, origins, phases, type Activity, type Lookup, type Plan } from '@/core/pilots'
import { subjects, columns, fieldText } from '@/core/register'
import { useList, useRead } from '@/core/lists'
import { stamp, numeric, money } from '@/core/format'
import { currency, today } from '@/core/station'
import { useJump } from '@/core/params'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{plan:Plan}>()
const jump=useJump()
const path='pilots/'+props.plan.id
const start=ref(props.plan.from_date)
const end=ref(today.value)
const day=ref('')
const family=ref('')
const result=ref('')
const channel=ref('')
const receipt=ref('')
const token=ref('')
const selected=ref<Lookup>()
const {data,error,loading,refresh}=useRead<Activity>(path+'/activity',current(()=>({from:start.value,to:end.value})))
const records=useList<Lookup>(path+'/reads',current(()=>({
  family:family.value,channel:channel.value,receipt:receipt.value,token:token.value,result:result.value,date:day.value,
})),{size:15})
const fields=computed(()=>Object.keys({...selected.value?.previous_value,...selected.value?.proposed_value}))
function clear(){
  day.value=family.value=channel.value=receipt.value=token.value=result.value=''
}
</script>

<template>
  <div class="stack">
    <div class="surface">
      <div class="tools">
        <h3>岗位营业</h3>
        <label class="row-tight">自 <input v-model="start" type="date"></label>
        <label class="row-tight">至 <input v-model="end" type="date"></label>
        <button class="btn-link" @click="refresh();records.refresh()">刷新</button>
      </div>
      <AsyncState :error="error" :loading="loading" @retry="refresh">
        <template v-if="data">
          <dl class="paper-band">
            <div><dt>小票数</dt><dd>{{numeric(data.tickets)}}</dd></div>
            <div><dt>实收扣退</dt><dd>{{money(data.net,currency,true)}}</dd></div>
            <div><dt>折让</dt><dd>{{money(data.discounts,currency,true)}}</dd></div>
          </dl>
          <div class="grid-wrap" v-if="data.items.length">
            <table class="grid-table small">
              <thead><tr><th>岗位</th><th>取用</th><th class="num">查询</th><th class="num">小票</th>
                <th class="num">一致</th><th class="num">变动</th><th class="num">未领</th><th class="num">新增</th></tr></thead>
              <tbody>
                <tr v-for="(r,i) in data.items" :key="i">
                  <td><button class="btn-link" @click="clear();channel=r.channel;family=r.family">{{channels[r.channel]}} · {{subjects[r.family]}}</button></td>
                  <td>{{phases[r.mode]?.[0]}} / {{origins[r.source]}}</td>
                  <td class="num">{{numeric(r.lookups)}}</td><td class="num">{{numeric(r.receipts)}}</td>
                  <td class="num">{{numeric(r.agreed)}}</td><td class="num">{{numeric(r.changed)}}</td>
                  <td class="num">{{numeric(r.unlisted)}}</td><td class="num">{{numeric(r.introduced)}}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </AsyncState>
    </div>
    <div class="surface">
      <div class="section-heading"><h3>取号记录</h3><button class="btn-link" @click="clear">全部记录</button></div>
      <div class="tools">
        <select v-model="family" aria-label="资料类别"><option value="">全部资料</option>
          <option v-for="(name,k) in subjects" :key="k" :value="k">{{name}}</option>
        </select>
        <select v-model="channel" aria-label="岗位"><option value="">全部岗位</option>
          <option v-for="(name,k) in channels" :key="k" :value="k">{{name}}</option>
        </select>
        <select v-model="result" aria-label="取号结果"><option value="">全部结果</option>
          <option v-for="k in ['match','changed','unlisted','introduced']" :key="k" :value="k">{{conclusions[k][0]}}</option>
        </select>
        <input v-model="day" type="date" aria-label="取号营业日">
        <input v-model.trim="token" placeholder="原始号码" aria-label="原始号码">
        <input v-model.trim="receipt" placeholder="小票号" aria-label="小票号">
      </div>
      <RecordSet :source="records" label="未查到取号记录" hint="并行核对、试算和收银时会登记一次取用。" compact>
        <template #default="{items}">
          <table class="grid-table small">
            <thead><tr><th>时间</th><th>资料与号码</th><th>实际取用</th><th>版次</th><th>核对</th><th>小票</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.id">
                <td>{{stamp(r.registered_at)}}<p class="subtle">{{r.clerk||channels[r.channel]}}</p></td>
                <td>{{subjects[r.family]}}<p class="subtle mono">{{r.token}}</p></td>
                <td>{{origins[r.source]||r.source}}</td><td>{{r.revision||'—'}}</td>
                <td><StateTag :value="r.result" :terms="conclusions"/></td><td>{{r.receipt||'—'}}</td>
                <td><button class="btn-link" @click="selected=r">比对</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <Modal v-if="selected" title="营业时取用" :subtitle="selected.token+' · '+stamp(selected.registered_at)"
      size="lg" @close="selected=undefined">
      <div class="stack">
        <div class="row-between">
          <h3>{{channels[selected.channel]}}　{{phases[selected.mode]?.[0]}}</h3>
          <span>取用 {{origins[selected.source]}}</span>
        </div>
        <div class="surface grid-wrap">
          <table class="grid-table">
            <thead><tr><th>栏目</th><th>原档</th><th>新册</th></tr></thead>
            <tbody><tr v-for="field in fields" :key="field">
              <td>{{columns[field]||field}}</td>
              <td>{{fieldText(field,selected.previous_value?.[field],currency)}}</td>
              <td :class="{'emphasis':selected.proposed_value?.[field]!==selected.previous_value?.[field]}">
                {{fieldText(field,selected.proposed_value?.[field],currency)}}
              </td>
            </tr></tbody>
          </table>
        </div>
      </div>
      <template #actions>
        <button v-if="selected.receipt" class="btn" @click="jump.move('/hq/films',{ref:selected.receipt})">查原件</button>
        <button v-if="selected.object_id" class="btn-primary" @click="jump.move('/hq/master',{id:selected.object_id,family:selected.family})">查中心主档</button>
      </template>
    </Modal>
  </div>
</template>

<style scoped>
.emphasis{font-weight:700;color:var(--ink)}
</style>
