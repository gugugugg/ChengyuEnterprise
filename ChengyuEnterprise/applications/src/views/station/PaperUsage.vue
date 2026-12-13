<script setup lang="ts">
import { ref,watch } from 'vue'
import { Printer } from 'lucide-vue-next'
import { today,shop,operator } from '@/core/station'
import { paperUsage,type DailyUse } from '@/core/paperDesk'
import { numeric,timeOf } from '@/core/format'
import { printSheets } from '@/core/paper'
import { errorMessage } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

defineEmits<{close:[]}>()
const day=ref(today.value)
const rows=ref<DailyUse[]>([])
const error=ref('')
const reading=ref(false)
async function read() {
  const date=day.value
  error.value=''
  reading.value=true
  try {
    const data=date?await paperUsage(date):[]
    if(day.value===date) rows.value=data
  } catch(e) {
    if(day.value===date) error.value=errorMessage(e)
  } finally {
    if(day.value===date) reading.value=false
  }
}
watch(day,read,{immediate:true})
function paper() {
  printSheets({
    title:'耗材交接',meta:[shop.value.name+'　'+day.value,'制单　'+operator.value],
    columns:['设备序列号','末次出纸','有效联','其中补发','作废联','总用纸 mm'],
    rows:rows.value.map(r=>[r.serial,timeOf(r.late,true),r.good,r.reprints,r.scrap,r.length]),
    after:['交接人　　　　　　　　　复核人'],
  })
}
</script>

<template>
  <Modal title="耗材交接" :subtitle="shop.name" size="lg" @close="$emit('close')">
    <div class="stack">
      <label class="field-inline">出纸日期<input type="date" v-model="day" :max="today"></label>
      <AsyncState :loading="reading" :error="error" :empty="!rows.length" label="当日没有出纸记录" @retry="read">
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>设备序列号</th><th>末次出纸</th><th class="num">有效联</th><th class="num">其中补发</th><th class="num">作废联</th><th class="num">总用纸 mm</th></tr></thead>
            <tbody><tr v-for="r in rows" :key="r.serial">
              <td class="mono">{{ r.serial }}</td><td>{{ timeOf(r.late,true) }}</td><td class="num">{{ r.good }}</td>
              <td class="num">{{ r.reprints }}</td><td class="num">{{ r.scrap }}</td><td class="num weight">{{ numeric(r.length) }}</td>
            </tr></tbody>
          </table>
        </div>
        <small class="subtle">总用纸按各卷实际出纸长度合并，含废联。换机时按原设备序列号分列。</small>
      </AsyncState>
    </div>
    <template #actions><button class="btn" :disabled="reading||!rows.length||!!error" @click="paper"><Printer :size="16"/>打印交接记录</button></template>
  </Modal>
</template>
