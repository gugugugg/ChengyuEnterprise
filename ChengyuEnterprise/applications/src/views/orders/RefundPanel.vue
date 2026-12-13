<script setup lang="ts">
import { type RefundDetail,conditions,printRefund } from '@/core/trade'
import { doc } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { payments } from '@/core/labels'
import { storeName,workstation } from '@/core/station'
import { money,stamp,qty } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import DevicePrint from '@/shared/DevicePrint.vue'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];sale:[id:string];service:[id:string]}>()
const {data:r,error,loading,refresh}=useRead<RefundDetail>(doc('refunds',props.id))
</script>

<template>
  <Modal drawer size="lg" title="退款详情" :subtitle="id" @close="emit('close')">
    <AsyncState :error="error" :loading="loading" @retry="refresh">
      <div class="stack-wide" v-if="r">
        <div class="row-between wrap">
          <div>
            <h3>退款金额 · {{ r.currency }}</h3>
            <strong class="price-big">{{ money(r.amount,r.currency,true) }}</strong>
          </div>
          <DocRef :code="id" label="退款单号"/>
        </div>
        <dl class="detail-grid three">
          <div><dt>原小票</dt><dd><DocRef :code="r.order_id" link @open="emit('sale',r.order_id)"/></dd></div>
          <div><dt>退款时间</dt><dd>{{ stamp(r.created_at) }}</dd></div>
          <div><dt>经办人</dt><dd>{{ r.operator }}</dd></div>
          <div><dt>销售门店</dt><dd>{{ storeName(r.sale_store) }}</dd></div>
          <div><dt>退货门店</dt><dd>{{ storeName(r.store_id) }}</dd></div>
          <div><dt>其中税额</dt><dd>{{ money(r.tax,r.currency) }}</dd></div>
          <div v-if="r.service_id"><dt>工单号</dt><dd><DocRef :code="r.service_id" link @open="emit('service',r.service_id)"/></dd></div>
          <div class="span-all"><dt>退货原因</dt><dd>{{ r.reason }}</dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>退回商品</th><th class="num">数量</th><th class="num">退款金额</th><th>入库状态</th><th>流水</th></tr></thead>
            <tbody><tr v-for="item in r.lines" :key="item.position">
              <td>{{ item.name }}<span class="aux">{{ item.sku }} · 原行 {{ item.original_position }}</span></td>
              <td class="num">{{ qty(item.qty_milli) }}</td><td class="num">{{ money(item.amount,r.currency) }}</td>
              <td>{{ conditions[item.kind] }}<span class="aux">{{ item.batch }}</span></td>
              <td><DocRef :code="item.movement" label="库存流水"/></td>
            </tr></tbody>
          </table>
        </div>
        <h3>退款去向</h3>
        <div v-for="(p,i) in r.payments" :key="i" class="row-between">
          <span>{{ payments[p.method] }}　<span class="gloss">{{ p.reference }}</span></span>
          <strong>{{ money(p.amount,r.currency,true) }}</strong>
        </div>
        <p v-if="!r.payments.length" class="gloss">本次退货无需退款。</p>
      </div>
    </AsyncState>
    <template #actions>
      <RouterLink v-if="workstation.role==='hq'" class="btn-link" :to="{path:'/hq/ledger',query:{q:id}}">关联分录</RouterLink>
      <span class="grow"/>
      <DevicePrint v-if="r" :id="id" template="refund" label="打印退款凭条" @paper="printRefund(r)"/>
      <button class="btn" @click="emit('close')">关闭</button>
    </template>
  </Modal>
</template>
