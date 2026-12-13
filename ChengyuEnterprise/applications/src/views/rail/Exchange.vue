<script setup lang="ts">
import { ref } from 'vue'
import { currency, operator } from '@/core/station'
import { current, deliver, read, issue } from '@/core/district'
import { saveCopy } from '@/core/concourse'
import { useAction, notify } from '@/core/notices'
import { money } from '@/core/format'
import { useRead } from '@/core/lists'
import { position, remarks, type Proof, type Paper } from '@/core/rail'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{id:string;day:string}>()
const path='rail/orders/'+props.id
const date=ref(props.day)
const who=ref(operator.value)
const claim=ref(false)
const only=ref(false)
const encoding=ref('gb18030')
const {perform,working,reason}=useAction()
const {data:sample,error,loading,refresh}=useRead<Proof>(path+'/inspect',current(()=>({day:date.value})))
function exportCard(mode:string){
  perform(async()=>{
    if(mode==='sgd')return saveCopy(path)
    const params={day:date.value,encoding:encoding.value}
    const out=mode==='claim'
      ?await issue<Paper>(path+'/claim',{...params,received:who.value})
      :await read<Paper>(path+'/paper',{...params,format:mode})
    deliver(out)
    claim.value=false
    notify(mode==='claim'?'已登记领签':'已导出 '+out.name,out.count+' 张　'+out.bytes+' 字节')
  },mode==='claim')
}
</script>

<template>
  <div class="stack">
    <div class="actions">
      <label class="row-tight">制卡日<input type="date" v-model="date"></label>
      <select v-model="encoding" aria-label="输出编码">
        <option value="gb18030">GB18030</option><option value="utf-8">UTF-8</option>
      </select>
      <span class="grow"/>
      <button class="btn" :disabled="working" @click="exportCard('sgd')">机读卡 SGD</button>
      <button class="btn" :disabled="working" @click="exportCard('csv')">交换表 CSV</button>
      <button class="btn-primary" @click="claim=true">打印领签单</button>
    </div>
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <template v-if="sample">
        <div class="row-tight">
          <p>领签单 {{sample.pages}} 页　共 {{sample.pieces}} 张　差异 {{sample.incorrect}}</p>
          <span class="grow"/>
          <label class="row-tight"><input v-model="only" type="checkbox">只看差异</label>
        </div>
        <div class="surface grid-wrap">
          <table class="grid-table small">
            <thead><tr><th>签位</th><th>品名</th><th>单位</th><th class="num">档案价</th>
              <th class="num">卡内基价</th><th class="num">纸签价</th><th class="num">签样价</th>
              <th class="num">实显价</th><th>差异</th></tr></thead>
            <tbody><tr v-for="r in sample.rows.filter(r=>!only||!r.consistent)" :key="r.position">
              <td>{{position(r.address)}}</td>
              <td>{{r.title}}<p class="subtle">{{r.sku}}</p></td><td>{{r.unit}}</td>
              <td class="num">{{money(r.basis,currency)}}</td><td class="num">{{money(r.price,currency)}}</td>
              <td class="num">{{money(r.paper,currency)}}</td><td class="num">{{money(r.screen,currency)}}</td>
              <td class="num">{{money(r.display,currency)}}</td>
              <td :class="{diff:!r.consistent}">{{remarks(r.differences)||'相符'}}</td>
            </tr></tbody>
          </table>
          <p v-if="only&&!sample.incorrect" class="tools subtle">本次没有差异。</p>
        </div>
        <p class="subtle">档案及卡内基价均按整件或每千克列示。实显价取该次下发的回条，未写入时留空。</p>
      </template>
    </AsyncState>
    <Modal v-if="claim" title="登记领签" :subtitle="id+' · '+date" submit="领签并下载"
      :pending="working" :error="reason" @close="claim=false" @submit="exportCard('claim')">
      <label class="field"><span>领签人</span><input v-model.trim="who" required autofocus></label>
    </Modal>
  </div>
</template>

<style scoped>
.diff { color:var(--copper-dark) }
</style>
