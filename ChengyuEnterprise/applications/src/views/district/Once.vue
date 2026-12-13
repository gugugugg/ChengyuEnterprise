<script setup lang="ts">
import { computed } from 'vue'
import { ArrowUpRight } from 'lucide-vue-next'
import { current, display } from '@/core/district'
import { compared, type Comparison } from '@/core/proof'
import { currency } from '@/core/station'
import { stamp } from '@/core/format'
import { useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{ sheet:string; n:number; left?:string; right?:string }>()
defineEmits<{close:[]; convert:[id:string]}>()
const {data:record,error,loading,refresh}=useRead<Comparison>(
  ()=>'balance-sheets/'+props.sheet+'/rows/'+props.n,current())
const lines=computed(()=>{
  const item=record.value
  if (!item) return []
  return item.columns.map(col=>{
    const difference=item.changes.find(f=>f.key_name===col.key)
    return {
      ...col, left:display(item.source_record[col.key],col.format,currency.value),
      right:display(item.target_record[col.key],col.format,currency.value), difference,
      gap:display(difference?.amount,col.format,currency.value),
      tolerance:display(difference?.allowance,col.format,currency.value),
    }
  })
})
const sources=computed(()=>{
  const item=record.value
  if (!item) return []
  return [
    ...(item.source_trace || []).map(r=>({...r,source:props.left || '左表'})),
    ...(item.target_trace || []).map(r=>({...r,source:props.right || '右表'})),
  ]
})
const {page,size,portion,count}=useRows(sources,10)
</script>

<template>
  <Modal title="逐栏核对" :subtitle="sheet+' / '+n" size="lg" drawer @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="record" class="stack">
        <div class="row-between wrap">
          <div><h2>{{record.sheet_name}}</h2><p class="stub-number">{{record.local_key}}</p></div>
          <StateTag :value="record.situation" :terms="compared" dot />
        </div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr>
              <th>栏目</th><th class="num">{{left||'左表'}}</th><th class="num">{{right||'右表'}}</th>
              <th class="num">右减左</th><th class="num">容许额</th>
            </tr></thead>
            <tbody>
              <tr v-for="line of lines" :key="line.key" :class="{changed:line.difference,allowed:line.difference?.accepted}">
                <td class="nowrap">{{line.label}}</td>
                <td class="num">{{line.left}}</td><td class="num">{{line.right}}</td>
                <td class="num">{{line.gap}}</td><td class="num">{{line.tolerance}}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="sources.length">
          <div class="row-between wrap">
            <h3>来源明细</h3><span class="gloss">左 {{record.branch_count}} 行　右 {{record.center_count}} 行</span>
          </div>
          <div class="grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>来源</th><th class="num">行号</th><th>引用号</th><th>时刻</th></tr></thead>
              <tbody>
                <tr v-for="(row,i) of portion" :key="i">
                  <td class="nowrap">{{row.source}}</td><td class="num">{{row.line}}</td>
                  <td class="mono">{{row.reference||'—'}}</td><td class="nowrap">{{stamp(row.stamp)}}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <Pager v-if="count>size" v-model="page" v-model:size="size" :total="count" compact />
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="$emit('close')">返回</button>
      <button v-if="record?.case_id" class="btn-primary" @click="$emit('convert',record.case_id)">
        查看差异单 <ArrowUpRight :size="15" />
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.grid-table .changed td { background: var(--peach); color: var(--copper-dark) }
.grid-table .changed.allowed td { background: var(--mist); color: var(--sea) }
h2 + p, h3 + p, .row-between + .grid-wrap { margin-top: 6px }
</style>
