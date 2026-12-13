<script setup lang="ts">
import { computed, ref } from 'vue'
import { columns, currencyFields, fieldText, type Sheet } from '@/core/register'
import { amountStep, fromMinor, toMinor } from '@/core/format'
import { currency } from '@/core/station'
import { X } from 'lucide-vue-next'

const props=defineProps<{body:Sheet}>()
const correction=defineModel<Sheet>({required:true})
const key=ref('')
const controls=computed(()=>Object.entries(props.body)
  .filter(([,v])=>v===null||typeof v!=='object')
  .map(([k])=>k).filter(k=>!(k in correction.value)))
function add() {
  const k=key.value
  if(k)correction.value={...correction.value,[k]:props.body[k]??''}
  key.value=''
}
function remove(k:string) {
  const next={...correction.value}
  delete next[k]
  correction.value=next
}
function edit(k:string,value:unknown) {
  correction.value={...correction.value,[k]:value}
}
</script>

<template>
  <div class="stack">
    <div class="row-tight">
      <select aria-label="选择勘误栏目" v-model="key">
        <option value="">选择勘误栏目</option>
        <option v-for="k in controls" :key="k" :value="k">{{columns[k]||k}}</option>
      </select>
      <button type="button" class="btn" @click="add" :disabled="!key">添加栏目</button>
    </div>
    <div v-for="(value,k) in correction" :key="k" class="edit-line">
      <label class="field">
        <span>{{columns[k]||k}}　<small class="subtle">原值 {{fieldText(k,body[k],currency)}}</small></span>
        <select v-if="typeof value==='boolean'" :value="String(value)" @change="edit(k,($event.target as HTMLSelectElement).value==='true')">
          <option value="true">是</option><option value="false">否</option>
        </select>
        <input v-else-if="typeof value==='number' && currencyFields.has(k)" type="number"
          :step="amountStep(currency)" :value="fromMinor(value,currency)" required
          @change="edit(k,toMinor(($event.target as HTMLInputElement).value,currency))">
        <input v-else-if="typeof value==='number'" type="number" :value="value" required
          @change="edit(k,Number(($event.target as HTMLInputElement).value))">
        <input v-else :value="value" @input="edit(k,($event.target as HTMLInputElement).value)">
      </label>
      <button type="button" class="btn-icon" :aria-label="'移除'+(columns[k]||k)" @click="remove(k)"><X :size="16"/></button>
    </div>
  </div>
</template>

<style scoped>
.edit-line{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px;align-items:end}
</style>
