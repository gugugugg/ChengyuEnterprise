<script setup lang="ts">
import { computed, ref } from 'vue'
import { Printer } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { depot, operator } from '@/core/station'
import { qty, shortDate } from '@/core/format'
import { printSheets } from '@/core/paper'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import { type Pick } from './outbound'
import { depotQuery } from './stock'

const props = defineProps<{reference:string}>()
defineEmits<{close:[]}>()
const {data,loading,error,refresh} = useRead<{picks:Pick[]}>('stock/pick-list',()=>({
  ...depotQuery(),ref:props.reference,
}))
const checked = ref<number[]>([])
const picked = computed(()=>data.value?.picks || [])
function print() {
  printSheets({
    title:depot.value.name+' · 拣货单',
    meta:[props.reference+'　'+operator],
    columns:['货位','货号','商品','批号','到期日','数量','单位','复核'],
    rows:picked.value.map(r=>[r.bin,r.sku,r.name,r.batch,shortDate(r.expires),qty(r.qty_milli),r.unit,'']),
    after:['拣货员　　　　　　　　　复核员　　　　　　　　　签收人'],
  })
}
</script>

<template>
  <Modal size="lg" title="拣货单" :subtitle="depot.name+' · '+reference" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" :empty="!picked.length" label="该单已没有待拣商品" @retry="refresh">
      <div class="stack">
        <div class="row-between wrap">
          <span class="subtle">按货位顺序核对，出库需在预留行确认。</span>
          <span>已核 {{ checked.length }} / {{ picked.length }}</span>
        </div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead>
              <tr><th>核对</th><th>货位</th><th>商品</th><th>批号</th><th>到期日</th><th class="num">应拣</th></tr>
            </thead>
            <tbody>
              <tr v-for="(r,i) in picked" :key="i" :class="{selected:checked.includes(i)}">
                <td><input type="checkbox" :value="i" :aria-label="'核对'+r.sku" v-model="checked"></td>
                <td class="mono">{{ r.bin }}</td>
                <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }}</span></td>
                <td>{{ r.batch }}</td>
                <td class="timestamp">{{ shortDate(r.expires) }}</td>
                <td class="num weight">{{ qty(r.qty_milli) }} {{ r.unit }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button class="btn-primary" @click="print" :disabled="!picked.length"><Printer :size="16"/>打印拣货单</button>
    </template>
  </Modal>
</template>
