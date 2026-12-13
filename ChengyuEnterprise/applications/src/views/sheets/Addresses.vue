<script setup lang="ts">
import { Plus, X } from 'lucide-vue-next'
import { type Recipient } from '@/core/workbooks'

const rows=defineModel<Recipient[]>({required:true})
function append(){
  rows.value.push({recipient:'',desk:''})
}
</script>

<template>
  <div class="stack">
    <div v-for="(row,i) in rows" :key="i" class="actions">
      <label class="field grow"><span>收件人 {{i+1}}</span><input v-model.trim="row.recipient" placeholder="姓名或岗位" required></label>
      <label class="field grow"><span>单位或柜组</span><input v-model.trim="row.desk" placeholder="部门、传阅岗"></label>
      <button type="button" class="btn-icon" :aria-label="'移除第 '+(i+1)+' 位收件人'" @click="rows.splice(i,1)"><X :size="16"/></button>
    </div>
    <div><button type="button" class="btn-link" @click="append"><Plus :size="15"/>添加收件人</button></div>
  </div>
</template>
