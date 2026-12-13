<script setup lang="ts">
import { computed,ref } from 'vue'
import { useRead } from '@/core/lists'
import { type RequestDetail,type Available,type AvailableLine,modes } from '@/core/onlineCare'
import { type OrderInfo,command } from '@/core/commerce'
import { conditions } from '@/core/trade'
import { post } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import { money,qty } from '@/core/format'
import StepQty from '@/shared/StepQty.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{order:OrderInfo}>()
const emit=defineEmits<{close:[];saved:[r:RequestDetail]}>()
const o=props.order
const mode=ref('counter')
const address=ref(o.address||'')
const phone=ref(o.phone)
const description=ref('')
const disposition=ref('inspect')
const picked=ref<Record<number,number>>({})
const {working,reason,perform}=useAction()
const {data:stock,error,loading,refresh}=useRead<Available>('online/returnable',{store_id:o.store_id,order_id:o.id})
const rows=computed(()=>stock.value?.items.filter(x=>x.available>0)||[])
const lines=computed(()=>rows.value.filter(x=>!!picked.value[x.position]).map(x=>({
  position:x.position,sku:x.sku,qty_milli:picked.value[x.position],kind:disposition.value,
})))
function toggle(row:AvailableLine) {
  picked.value[row.position]=picked.value[row.position]?0:row.available
}
function save() {
  perform(async()=>{
    const data=await post<RequestDetail>('online/returns',{
      ...command(o.store_id),order_id:o.id,reason:description.value,mode:mode.value,
      disposition:disposition.value,phone:phone.value,address:address.value,lines:lines.value,
    })
    notify('线上售后已登记',data.id)
    emit('saved',data)
  },true)
}
</script>

<template>
  <Modal title="受理线上售后" :subtitle="o.id" size="lg" :pending="working" :disabled="!lines.length"
    submit="提交申请" :error="reason" @close="$emit('close')" @submit="save">
    <AsyncState :loading :error :empty="!rows.length" label="此单可退商品均已登记" @retry="refresh">
      <div class="stack">
        <div class="row-between">
          <strong>{{ o.recipient }}　{{ o.phone }}</strong>
          <span class="gloss">剩余可退金额 {{ money(stock?.remaining,o.currency,true) }}</span>
        </div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr>
              <th>选择退货商品</th><th class="num">已售</th><th class="num">已受理</th>
              <th class="num">可申请</th><th>退回数量</th>
            </tr></thead>
            <tbody><tr v-for="item in rows" :key="item.position">
              <td>
                <label class="row-tight">
                  <input type="checkbox" :checked="!!picked[item.position]" @change="toggle(item)">
                  {{ item.name }}
                </label><span class="aux mono">{{ item.sku }}</span>
              </td>
              <td class="num">{{ qty(item.qty_milli) }}</td><td class="num">{{ qty(item.outstanding) }}</td>
              <td class="num weight">{{ qty(item.available) }} {{ item.unit }}</td>
              <td>
                <StepQty v-if="picked[item.position]" v-model="picked[item.position]" :label="item.name+'退回数量'"
                  :max="item.available" :weighted="item.unit==='kg'||item.available%1000!==0"/>
              </td>
            </tr></tbody>
          </table>
        </div>
        <div class="form-grid three">
          <label class="field">退回方式
            <select v-model="mode"><option v-for="(label,key) in modes" :key :value="key">{{ label }}</option></select>
          </label>
          <label class="field">入库状态
            <select v-model="disposition"><option v-for="(label,key) in conditions" :key :value="key">{{ label }}</option></select>
          </label>
          <label class="field">联系电话<input type="tel" v-model.trim="phone" required></label>
          <label v-if="mode!=='counter'" class="field span-all">回程取件地址<input v-model.trim="address" :required="mode==='pickup'"></label>
        </div>
        <label class="field">申请原因<textarea rows="2" v-model.trim="description" required/></label>
      </div>
    </AsyncState>
  </Modal>
</template>
