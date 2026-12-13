<script setup lang="ts">
import { ref } from 'vue'
import { Download,Printer } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import type { TrialPeriod } from '@/core/finance'
import { shop,today,currency } from '@/core/station'
import { storeQuery } from '@/core/catalog'
import { money } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import DateRange from '@/shared/DateRange.vue'
import TrialGrid from './TrialGrid.vue'

const props=defineProps<{from?:string;to?:string}>()
defineEmits<{close:[];open:[key:string,from:string,to:string]}>()
const end=ref(props.to||today.value)
const start=ref(props.from||end.value.slice(0,7)+'-01')
const all=ref(false)
const table=ref<InstanceType<typeof TrialGrid>>()
const {data,loading,error,refresh}=useRead<TrialPeriod>('finance/trial',()=>({
  ...storeQuery(),from:start.value,to:end.value,all:all.value,
}))
function save(print=false) {
  table.value?.exportTable('试算平衡表_'+end.value,[shop.value.name+'　'+currency.value,start.value+' 至 '+end.value],print)
}
</script>

<template>
  <Modal size="lg" title="试算平衡" :subtitle="shop.name+' · '+currency" @close="$emit('close')">
    <div class="stack">
      <DateRange v-model:from="start" v-model:to="end" presets/>
      <div class="row-between wrap">
        <label class="option"><input type="checkbox" v-model="all">含无发生科目</label>
        <span v-if="data" :class="data.balanced?'tag green':'tag red'">
          {{ data.balanced?'本期借贷平衡':'相差 '+money(data.totals.debit-data.totals.credit,currency) }}
        </span>
      </div>
      <AsyncState :error="error" :loading="loading" @retry="refresh">
        <TrialGrid v-if="data" ref="table" :lines="data.lines" :unit="data.currency" interactive @open="$emit('open',$event,start,end)"/>
      </AsyncState>
    </div>
    <template #actions>
      <button class="btn" :disabled="!data?.lines.length" @click="save(true)"><Printer :size="16"/>打印</button>
      <button class="btn-primary" :disabled="!data?.lines.length" @click="save()"><Download :size="16"/>导出试算表</button>
    </template>
  </Modal>
</template>
