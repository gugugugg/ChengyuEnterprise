<script setup lang="ts">
import { computed,ref } from 'vue'
import { useRead } from '@/core/lists'
import { doc,post } from '@/core/rpc'
import { type OrderInfo,type PackingPlan,command } from '@/core/commerce'
import { qty,milli } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{order:OrderInfo}>()
const emit=defineEmits<{saved:[r:OrderInfo];close:[]}>()
const o=props.order
const again=o.status==='picking'
const capacity=ref<number|string>('18')
const grams=computed(()=>milli(capacity.value))
const {data:plan,loading,error,refresh}=useRead<PackingPlan>(doc('web-orders',o.id,'packing'),()=>({
  store_id:o.store_id,capacity_grams:grams.value,
}),()=>grams.value>0)
const {working,perform,reason}=useAction()
const products=new Map(o.lines.map(line=>[line.position,line]))
function save() {
  perform(async()=>{
    const result=await post<OrderInfo>(doc('web-orders',o.id,again?'repack':'pick'),{
      ...command(o.store_id),capacity_grams:grams.value,
    })
    notify('装箱完成',result.parcels.length+' 箱')
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal :title="again?'重新装箱':'拣货装箱'" :subtitle="o.id" size="lg" :submit="again?'替换原装箱单':'确认装箱'"
    :pending="working" :error="reason" :disabled="!plan||loading" @close="$emit('close')" @submit="save">
    <div class="stack">
      <div class="row-between wrap">
        <label class="field-inline">单箱限重（kg）
          <input type="number" min="0.001" step="0.001" v-model="capacity" required>
        </label>
        <span v-if="plan">预计 {{ plan.parcels.length }} 箱　·　{{ qty(plan.weight_grams) }} kg</span>
      </div>
      <p class="warning" v-if="again">原有箱号与封签将重新登记。</p>
      <AsyncState :loading :error @retry="refresh">
        <div class="surface" v-for="p in plan?.parcels" :key="p.stencil">
          <div class="tools">
            <strong>{{ p.storage }}　{{ p.number }} 号箱</strong>
            <span class="mono gloss">{{ p.stencil }}</span><span class="grow"/>
            <span>{{ qty(p.weight_grams) }} kg</span>
          </div>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>商品</th><th>拣货要求</th><th class="num">配量</th><th class="num">重量（kg）</th></tr></thead>
              <tbody><tr v-for="item in p.items" :key="item.position">
                <td>{{ products.get(item.position)?.name }}<span class="aux mono">{{ item.sku }}</span></td>
                <td>{{ products.get(item.position)?.notes||'—' }}</td>
                <td class="num">{{ qty(item.qty_milli) }} {{ products.get(item.position)?.unit }}</td>
                <td class="num">{{ qty(item.weight_grams) }}</td>
              </tr></tbody>
            </table>
          </div>
        </div>
      </AsyncState>
    </div>
  </Modal>
</template>
