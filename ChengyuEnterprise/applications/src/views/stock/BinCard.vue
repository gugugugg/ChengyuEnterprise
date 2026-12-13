<script setup lang="ts">
import { ref } from 'vue'
import { Pencil, Printer } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { doc, post } from '@/core/rpc'
import { useAction, notify } from '@/core/notices'
import { qty, milli, quantityInput, ratio, shortDate } from '@/core/format'
import { depot } from '@/core/station'
import { printSheets } from '@/core/paper'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import { type Lot, depotQuery, depotForm } from './stock'
import { type BinInfo, condition, qualityTerms, temperature } from './quality'
import Relocate from './Relocate.vue'

type Record = BinInfo & {lines:Lot[];available_milli:number}
const props = defineProps<{code:string}>()
const emit = defineEmits<{close:[];changed:[]}>()
const {data:bin,refresh,error,loading} = useRead<Record>(() => doc('bins',props.code),depotQuery)
const {working,perform,reason} = useAction()
const editing = ref(false)
const capacity = ref('')
const open = ref(true)
const picking = ref(true)
const lot = ref<Lot>()

function edit() {
  if (!bin.value) return
  editing.value = true
  capacity.value = quantityInput(bin.value.max_milli)
  open.value = bin.value.status === 'open'
  picking.value = !!bin.value.picking
}
function save() {
  perform(async () => {
    await post(doc('bins',props.code,'configure'),{
      ...depotForm(),max_milli:milli(capacity.value),
      picking:Number(picking.value),status:open.value?'open':'closed',
    })
    editing.value = false
    changed()
    notify('货位已更新',props.code)
  },true)
}
function changed() {
  lot.value = undefined
  refresh()
  emit('changed')
}
function print() {
  const b = bin.value!
  printSheets({
    title:depot.value.name+' · '+b.code+' 货位卡',
    meta:[b.section+'　'+temperature(b.temperature)+'　'+(b.picking?'拣选位':'存储位')],
    columns:['商品','批号','到期日','状态','余量','单位'],
    rows:b.lines.map(r=>[r.name,r.batch,shortDate(r.expires),condition(r.status),qty(r.qty_milli),r.unit]),
    after:['占用 '+qty(b.used_milli)+' / '+qty(b.max_milli), '复核人'],
  })
}
</script>

<template>
  <Modal :title="'货位 '+code" :subtitle="depot.name" size="lg" drawer @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack-wide" v-if="bin">
        <div class="row-between">
          <div class="row">
            <span>{{ bin.section }} · {{ temperature(bin.temperature) }}</span>
            <span class="tag">{{ bin.picking?'拣选位':'存储位' }}</span>
            <span class="tag" :class="bin.status==='open'?'green':''">{{ bin.status==='open'?'开放':'关闭' }}</span>
          </div>
          <button class="btn-link" @click="edit"><Pencil :size="14"/>设置</button>
        </div>
        <dl class="detail-grid three">
          <div><dt>已用容量</dt><dd>{{ qty(bin.used_milli) }}</dd></div>
          <div><dt>剩余容量</dt><dd>{{ qty(bin.available_milli) }}</dd></div>
          <div><dt>占用率</dt><dd>{{ ratio(bin.used_milli,bin.max_milli) }}%</dd></div>
        </dl>
        <h3>货位批次 · {{ bin.lines.length }}</h3>
        <div v-if="!bin.lines.length" class="notch">此货位尚未存放商品</div>
        <div v-else class="grid-wrap line">
          <table class="grid-table small">
            <thead><tr><th>商品</th><th>批号</th><th>到期日</th><th>状态</th><th class="num">余量</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="r in bin.lines" :key="r.id">
                <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }}</span></td>
                <td>
                  <RouterLink class="btn-link" :to="{path:'/warehouse/lots',query:{id:r.id}}">{{ r.batch }}</RouterLink>
                </td>
                <td class="timestamp">{{ shortDate(r.expires) }}</td>
                <td><StateTag :value="r.status" :terms="qualityTerms"/></td>
                <td class="num">{{ qty(r.qty_milli) }} {{ r.unit }}</td>
                <td><button class="btn-link" @click="lot=r">移库</button></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="print" :disabled="!bin"><Printer :size="16"/>打印货位卡</button>
      <button class="btn-primary" @click="emit('close')">完成</button>
    </template>
  </Modal>
  <Modal
    v-if="editing && bin" title="货位设置" :subtitle="bin.section+' · '+bin.code" size="sm"
    submit="保存" :pending="working" :error="reason" @submit="save" @close="editing=false"
  >
    <div class="stack-wide">
      <label class="field">
        <span class="required">货位总容量</span>
        <input v-model="capacity" type="number" step="0.001" :min="quantityInput(bin.used_milli)" required>
        <small>已占用 {{ qty(bin.used_milli) }}</small>
      </label>
      <label class="switchline">开放货位<input v-model="open" type="checkbox"></label>
      <label class="switchline">允许拣选<input v-model="picking" type="checkbox"></label>
    </div>
  </Modal>
  <Relocate v-if="lot" :lot="lot" @close="lot=undefined" @saved="changed"/>
</template>
