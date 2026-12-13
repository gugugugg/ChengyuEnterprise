<script setup lang="ts">
import { computed, ref } from 'vue'
import { Printer, Truck } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { doc, post } from '@/core/rpc'
import { warehouseName, operator } from '@/core/station'
import { notify, useAction } from '@/core/notices'
import { qty, milli, quantityInput, stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import MovementCard from './MovementCard.vue'
import { type Transfer, type TransferLine, remaining, direction, printTransfer, transferStates } from './outbound'

const props = defineProps<{id:string}>()
const emit = defineEmits<{close:[];changed:[]}>()
const {data:form,error,loading,refresh} = useRead<Transfer>(doc('transfers',props.id))
const {working,perform,reason} = useAction()
const flow = ref('')
const cancelling = ref(false)
const accepting = ref(false)
const unsettled = computed(() => form.value?.status === 'transit')
const items = ref<{line:TransferLine;accept:string;reject:string}[]>([])
const records = computed(() => items.value.map(row=>({
  position:row.line.position,sku:row.line.sku,qty_milli:milli(row.accept),rejected_milli:milli(row.reject),
})).filter(row=>row.qty_milli || row.rejected_milli))
const received = computed(() => records.value.reduce((n,r)=>n+r.qty_milli,0))
const rejected = computed(() => records.value.reduce((n,r)=>n+r.rejected_milli,0))
const pending = computed(() => (form.value?.in_transit_milli || 0) - received.value-rejected.value)
function prepare() {
  items.value = form.value!.lines.filter(r=>remaining(r)>0).map(line=>({line,accept:quantityInput(remaining(line)),reject:'0'}))
  reason.value = ''
  accepting.value = true
}
function reset() {
  for (const row of items.value) row.accept = row.reject = '0'
}
function receive() {
  perform(async () => {
    const row = items.value.find(r=>milli(r.accept)+milli(r.reject)>remaining(r.line))
    if (row) throw new Error('第 '+row.line.position+' 行签收与退运合计超过待签数')
    form.value = await post<Transfer>(doc('transfers',props.id,'receive'),{
      operator:operator.value,warehouse_id:form.value!.to_warehouse_id,lines:records.value,
    })
    emit('changed')
    accepting.value = false
    notify(unsettled.value?'已登记本次收货':'调拨已结清',props.id)
  },true)
}
async function cancel(note:string) {
  form.value = await post<Transfer>(doc('transfers',props.id,'cancel'),{operator:operator.value,reason:note})
  notify('未签收部分已退回原仓',props.id)
  emit('changed')
}
</script>

<template>
  <Modal
    size="xl" drawer title="调拨单" :subtitle="id" @close="emit('close')"
  >
    <template #extra>
      <button class="btn-icon" title="打印调拨单" :disabled="!form" @click="form && printTransfer(form)"><Printer :size="17"/></button>
    </template>
    <AsyncState :error="error" :loading="loading" @retry="refresh">
      <div v-if="form" class="stack-wide">
        <div class="row-between wrap">
          <h3 class="row"><Truck :size="19" class="accent"/>{{ direction(form) }}</h3>
          <StateTag :value="form.status" :terms="transferStates"/>
        </div>
        <dl class="detail-grid three">
          <div><dt>出库时间</dt><dd>{{ stamp(form.created_at) }}</dd></div>
          <div><dt>交运人</dt><dd>{{ form.operator }}</dd></div>
          <div><dt>承运方</dt><dd>{{ form.courier || '—' }}</dd></div>
          <div><dt>外部单号</dt><dd>{{ form.reference || '—' }}</dd></div>
          <div><dt>签收时间</dt><dd>{{ stamp(form.received_at) }}</dd></div>
          <div><dt>签收人</dt><dd>{{ form.received_by || '—' }}</dd></div>
          <div class="span-all" v-if="form.notes"><dt>备注</dt><dd>{{ form.notes }}</dd></div>
          <div class="span-all" v-if="form.reason"><dt>取消原因</dt><dd>{{ form.reason }}</dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>行</th><th>调拨商品</th><th>单位</th><th class="num">发出</th><th class="num">签收</th><th class="num">退回</th><th class="num">在途</th><th>流水</th></tr></thead>
            <tbody>
              <tr v-for="line in form.lines" :key="line.position">
                <td class="dim">{{ line.position }}</td>
                <td><div class="main-item">{{ line.name }}</div><span class="aux">{{ line.sku }}</span></td>
                <td>{{ line.unit }}</td>
                <td class="num">{{ qty(line.qty_milli) }}</td>
                <td class="num">{{ qty(line.received_milli) }}</td>
                <td class="num">{{ qty(line.rejected_milli) }}</td>
                <td class="num" :class="{accent:remaining(line)}">{{ qty(remaining(line)) }}</td>
                <td>
                  <div class="row-buttons">
                    <button class="btn-link" @click="flow=line.sender_movement">出库</button>
                    <button v-if="line.receiver_movement" class="btn-link" @click="flow=line.receiver_movement">最近收货</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <RouterLink class="btn-link" :to="{path:'/warehouse/movements',query:{ref:id}}">本仓全部关联流水</RouterLink>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn-link danger" v-if="unsettled" @click="cancelling=true">取消剩余调拨</button>
      <span class="grow"/>
      <button class="btn" @click="emit('close')">关闭</button>
      <button v-if="unsettled" class="btn-primary" @click="prepare">办理签收</button>
    </template>
  </Modal>
  <Modal
    v-if="form && accepting" title="办理签收" :subtitle="warehouseName(form.to_warehouse_id)+' · '+operator"
    size="lg" submit="确认签收" :disabled="!records.length" :error="reason" :pending="working"
    @submit="receive" @close="accepting=false"
  >
    <div class="stack-wide">
      <div class="row-between wrap">
        <p class="subtle">未到货部分填零，退运量自动回到调出仓。</p>
        <button type="button" class="btn-link" @click="reset">本次全部置零</button>
      </div>
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>商品</th><th>单位</th><th class="num">待签</th><th>本次签收</th><th>本次退运</th></tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.line.position">
              <td><div class="main-item">{{ r.line.name }}</div><span class="aux">行 {{ r.line.position }} · {{ r.line.sku }}</span></td>
              <td>{{ r.line.unit }}</td>
              <td class="num">{{ qty(remaining(r.line)) }}</td>
              <td>
                <input v-model="r.accept" type="number" class="qty-field" min="0" :max="quantityInput(remaining(r.line))"
                  :step="r.line.weighted ? 0.001 : 1" :aria-label="r.line.sku+'签收量'" required>
              </td>
              <td>
                <input v-model="r.reject" type="number" class="qty-field" min="0" :max="quantityInput(remaining(r.line))"
                  :step="r.line.weighted ? 0.001 : 1" :aria-label="r.line.sku+'退运量'" required>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <dl class="detail-grid three">
        <div><dt>本次签收</dt><dd>{{ qty(received) }}</dd></div>
        <div><dt>本次退运</dt><dd>{{ qty(rejected) }}</dd></div>
        <div><dt>仍在途</dt><dd :class="{negative:pending<0}">{{ qty(pending) }}</dd></div>
      </dl>
    </div>
  </Modal>
  <Ask
    v-if="cancelling && form" title="取消剩余调拨" :subtitle="id"
    submit="退回调出仓" memo="取消原因" danger :operation="cancel" @close="cancelling=false"
  >
    <p>未签收的 {{ qty(form.in_transit_milli) }} 将退回{{ warehouseName(form.warehouse_id) }}，已收货部分保留。</p>
  </Ask>
  <MovementCard v-if="flow" :id="flow" @close="flow=''"/>
</template>
