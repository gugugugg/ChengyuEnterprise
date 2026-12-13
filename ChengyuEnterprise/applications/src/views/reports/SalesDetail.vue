<script setup lang="ts">
import { ref } from 'vue'
import { type Query } from '@/core/rpc'
import { useList } from '@/core/lists'
import { type Reading } from '@/core/reports'
import { qty,money,stamp,fromMinor } from '@/core/format'
import { currency,shop } from '@/core/station'
import { type ColumnSpec } from '@/core/export'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Download from '@/shared/Download.vue'

const props=defineProps<{group:string;refcode:string;title:string;criteria:Query}>()
defineEmits<{close:[]}>()
const kind=ref('sale')
const list=useList<Reading>('reports/sales/detail',()=>({
  ...props.criteria,kind:kind.value,group:props.group,code:props.refcode,
}),{size:20})
const cols:ColumnSpec<Reading>[]=[
  ['业务号',r=>r.id],['营业日',r=>r.business_date],['时间',r=>r.created_at],['原销售单',r=>r.sale_id],
  ['行',r=>r.position],['货号',r=>r.sku],['品名',r=>r.name],['数量',r=>r.qty_milli/1000],
  ['金额',r=>fromMinor(r.amount,currency.value)],['税款',r=>fromMinor(r.tax,currency.value)],
  ['营业员',r=>r.operator],['会员号',r=>r.member_id],
]
</script>

<template>
  <Modal :title="title+' · 单据明细'" :subtitle="shop.name+'　'+criteria.from+' 至 '+criteria.to" size="xl" drawer @close="$emit('close')">
    <div class="stack">
      <div class="row-between wrap">
        <div class="segments">
          <button :aria-pressed="kind==='sale'" @click="kind='sale'">销售行</button>
          <button :aria-pressed="kind==='refund'" @click="kind='refund'">退货行</button>
        </div>
        <Download path="reports/sales/detail" :query="list.params.value" :columns="cols" :file="title+'_'+(kind==='sale'?'销售':'退款')" :disabled="!list.total.value"/>
      </div>
      <div class="surface">
        <RecordSet :source="list" v-slot="{items}" scroll>
          <table class="grid-table">
            <thead><tr><th>单据号 / 时间</th><th>行</th><th>商品</th><th>操作人</th><th>会员号</th><th class="num">数量</th><th class="num">税额</th><th class="num">行金额</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id+'-'+r.position">
              <td>
                <RouterLink class="btn-link mono" :to="{path:'/hq/orders',query:kind==='refund'?{refund:r.id}:{id:r.sale_id}}">{{ r.id }}</RouterLink>
                <span class="aux">{{ stamp(r.created_at) }}</span>
              </td>
              <td>{{ r.position }}</td><td>{{ r.name }}<span class="aux">{{ r.sku }}</span></td>
              <td>{{ r.operator }}</td><td>{{ r.member_id||'—' }}</td><td class="num">{{ qty(r.qty_milli) }}</td>
              <td class="num">{{ money(r.tax,currency) }}</td><td class="num weight">{{ money(r.amount,currency) }}</td>
            </tr></tbody>
          </table>
        </RecordSet>
      </div>
      <p class="subtle" v-if="group==='method'">此处查看含该收款方式的整行商品金额；汇总表反映支付拆分。</p>
    </div>
  </Modal>
</template>
