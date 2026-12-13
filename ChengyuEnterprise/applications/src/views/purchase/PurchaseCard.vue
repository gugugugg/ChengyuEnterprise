<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowLeftRight, PackageCheck, Pencil, Printer } from 'lucide-vue-next'
import { doc, post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { notify } from '@/core/notices'
import { warehouseName, workstation } from '@/core/station'
import { money, qty, stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import { type Purchase, type VendorClaim, printable, orderStates, claimStates, claimMethods, vendorRoute } from './purchase'
import Receive from './Receive.vue'
import Revise from './Revise.vue'
import SupplierReturn from './SupplierReturn.vue'
import GoodsNote from './GoodsNote.vue'

const props=defineProps<{id:string;receive?:boolean}>()
const emit=defineEmits<{close:[];changed:[]}>()
const {data:order,error,loading,refresh} = useRead<Purchase>(doc('purchases',props.id))
const tab = ref('lines')
const operation = ref(props.receive ? 'receive' : '')
const note = ref('')
const active = computed(()=>['ordered','partial'].includes(order.value?.status || ''))
const partial = computed(()=>order.value?.status==='partial')
const available = computed(()=>order.value?.lines.some(r=>r.received_milli>r.returned_milli))
const total = computed(()=>order.value?.lines.reduce((n,row)=>n+row.total,0))
const tabs = computed(()=>[
  {name:'订单明细',key:'lines',count:order.value?.lines.length},
  {name:'收货记录',key:'receipts',count:order.value?.receipts.length},
  {name:'退供单据',key:'claims',count:order.value?.claims.length},
])
function updated(value:Purchase) {
  order.value = value
  operation.value = ''
  if (value.note_id) {
    tab.value = 'receipts'
    note.value = value.note_id
  }
  emit('changed')
}
async function finish(reason:string) {
  const path = doc('purchases',props.id,partial.value ? 'short-close' : 'cancel')
  const form = await post<Purchase>(path,{reason})
  notify(form.status==='closed'?'已短收结案':'采购单已取消',props.id)
  updated(form)
}
function returned(record:VendorClaim) {
  operation.value = ''
  notify('退供已登记', record.id)
  refresh()
  tab.value = 'claims'
  emit('changed')
}
</script>

<template>
  <Modal size="xl" drawer title="采购订单" :subtitle="id" @close="emit('close')">
    <template #extra>
      <button class="btn-icon" v-if="order" title="打印采购单" @click="printable(order)"><Printer :size="17"/></button>
    </template>
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="order" class="stack-wide">
        <div class="row-between wrap">
          <div>
            <h2>{{ order.supplier_name }}</h2>
            <RouterLink class="btn-link" :to="{path:vendorRoute(),query:{id:order.supplier_id}}">{{ order.supplier_id }}</RouterLink>
          </div>
          <StateTag :value="order.status" :terms="orderStates" dot/>
        </div>
        <dl class="detail-grid three">
          <div><dt>收货仓</dt><dd>{{ warehouseName(order.warehouse_id) }}</dd></div>
          <div><dt>采购员</dt><dd>{{ order.operator }}</dd></div>
          <div><dt>预计交货</dt><dd>{{ order.expected }}</dd></div>
          <div><dt>下单时间</dt><dd>{{ stamp(order.created_at) }}</dd></div>
          <div><dt>账期</dt><dd>{{ order.terms }} 天</dd></div>
          <div><dt>外部单号</dt><dd>{{ order.ref || '—' }}</dd></div>
          <div class="span-all" v-if="order.notes"><dt>备注</dt><dd>{{ order.notes }}</dd></div>
          <div class="span-all" v-if="order.reason"><dt>结案原因</dt><dd>{{ order.reason }}</dd></div>
        </dl>
        <dl class="ribbon breakdown">
          <div><dt>商品金额 · {{ order.currency }}</dt><dd>{{ money(total,order.currency) }}</dd></div>
          <div><dt>运费</dt><dd>{{ money(order.freight,order.currency) }}</dd></div>
          <div><dt>折让</dt><dd>{{ money(order.discount,order.currency) }}</dd></div>
          <div><dt>订单金额</dt><dd class="accent">{{ money(order.total,order.currency) }}</dd></div>
          <div><dt>已收成本</dt><dd>{{ money(order.received_cost,order.currency) }}</dd></div>
        </dl>
        <div class="tabs compact">
          <button v-for="t in tabs" :key="t.key" :aria-pressed="tab===t.key" @click="tab=t.key">
            {{ t.name }}<span class="tally">{{ t.count }}</span>
          </button>
        </div>
        <div v-if="tab==='lines'" class="grid-wrap line">
          <table class="grid-table small">
            <thead>
              <tr>
                <th>行</th><th>商品</th><th>交期</th><th class="num">采购量</th><th class="num">单价</th>
                <th class="num">实收</th><th class="num">拒收</th><th class="num">退供</th><th class="num">待收</th><th class="num">金额</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in order.lines" :key="r.position">
                <td class="dim">{{ r.position }}</td>
                <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }} · {{ r.unit }}</span></td>
                <td class="timestamp">{{ r.expected }}</td>
                <td class="num">{{ qty(r.qty_milli) }}</td>
                <td class="num">{{ money(r.cost,order.currency) }}<span v-if="r.agreement" class="aux">协议价</span></td>
                <td class="num">{{ qty(r.received_milli) }}</td>
                <td class="num">{{ qty(r.rejected_milli) }}</td>
                <td class="num">{{ qty(r.returned_milli) }}</td>
                <td class="num" :class="{accent:active && r.outstanding_milli}">{{ active?qty(r.outstanding_milli):'—' }}</td>
                <td class="num weight">{{ money(r.total,order.currency) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <template v-else-if="tab==='receipts'">
          <div class="grid-wrap line" v-if="order.receipts.length">
            <table class="grid-table small">
              <thead><tr><th>入库单</th><th>时间</th><th>经办</th><th>运单</th><th class="num">实收金额</th><th class="num">拒收金额</th></tr></thead>
              <tbody>
                <tr v-for="r in order.receipts" :key="r.id">
                  <td><DocRef :code="r.id" link @open="note=r.id"/></td>
                  <td class="timestamp">{{ stamp(r.created_at) }}</td>
                  <td>{{ r.operator }}</td>
                  <td>{{ r.waybill || '—' }}</td>
                  <td class="num">{{ money(r.accepted_cost,order.currency) }}</td>
                  <td class="num">{{ money(r.rejected_cost,order.currency) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="notch">尚无到货记录。</p>
        </template>
        <template v-else>
          <div class="grid-wrap line" v-if="order.claims.length">
            <table class="grid-table small">
              <thead><tr><th>退供单</th><th>货号</th><th>原因</th><th class="num">数量</th><th class="num">退供金额</th><th>状态</th><th>销账方式</th></tr></thead>
              <tbody>
                <tr v-for="r in order.claims" :key="r.id">
                  <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
                  <td>{{ r.sku }}</td>
                  <td class="memo">{{ r.reason }}</td>
                  <td class="num">{{ qty(r.qty_milli) }}</td>
                  <td class="num">{{ money(r.amount,order.currency) }}</td>
                  <td><StateTag :value="r.status" :terms="claimStates"/></td>
                  <td>{{ claimMethods[r.method||''] || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="notch">尚未办理采购退货。</p>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="active" class="btn-link danger" @click="operation='close'">{{ partial?'短收结案':'取消订单' }}</button>
      <span class="grow"/>
      <button v-if="available" class="btn" @click="operation='return'"><ArrowLeftRight :size="16"/>退供</button>
      <button v-if="active" class="btn" @click="operation='revise'"><Pencil :size="16"/>变更</button>
      <RouterLink v-if="active" class="btn" :to="{path:'/'+workstation.role+'/dock',query:{purchase:id}}">约车</RouterLink>
      <button v-if="active" class="btn-primary" @click="operation='receive'"><PackageCheck :size="16"/>登记收货</button>
      <button v-else class="btn-primary" @click="emit('close')">完成</button>
    </template>
  </Modal>
  <template v-if="order">
    <Receive v-if="operation==='receive' && active" :order="order" @saved="updated" @close="operation=''"/>
    <Revise v-else-if="operation==='revise'" :order="order" @saved="updated" @close="operation=''"/>
    <SupplierReturn v-else-if="operation==='return'" :order="order" @saved="returned" @close="operation=''"/>
    <Ask
      v-else-if="operation==='close'" :title="partial?'短收结案':'取消采购订单'" :subtitle="id"
      :submit="partial?'确认结案':'取消订单'" danger memo="原因" :operation="finish" @close="operation=''"
    >
      <p>{{ partial?'将保留已验收部分，剩余未到货部分停止跟进。':'取消后本单将无法继续办理收货。' }}</p>
    </Ask>
    <GoodsNote v-if="note" :id="note" :order="order" @close="note=''"/>
  </template>
</template>

<style scoped>
.breakdown { background: var(--light); border-radius: var(--small) }
.breakdown dd { font-size: 20px }
</style>
