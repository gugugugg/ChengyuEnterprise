<script setup lang="ts">
import { reactive } from 'vue'
import { X } from 'lucide-vue-next'
import { issue } from '@/core/district'
import { currency } from '@/core/station'
import { toMinor,amountStep } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import type { Fixture,Rack,Visit } from '@/core/aisles'
import Modal from '@/shared/Modal.vue'
import ProductLookup from '@/shared/ProductLookup.vue'
const props=defineProps<{record:Rack;fixtures:Fixture[];selection:string[]}>()
const emit=defineEmits<{close:[];saved:[batch:string]}>()
const {working,reason,perform}=useAction()
const rows=reactive<{sku:string;name:string;fixture:string;units:string;label:string;issue:string}[]>([])
function add(r:{sku:string;name:string}){
  rows.push({sku:r.sku,name:r.name,fixture:props.record.code,units:'',label:'',issue:''})
}
props.record.items.filter(r=>props.selection.includes(r.sku)).forEach(add)
function submit(){
  perform(async()=>{
    const items=rows.map(r=>({
      fixture:r.fixture,sku:r.sku,units:r.units,issue:r.issue,
      label:r.label===''?undefined:toMinor(r.label,currency.value),
    }))
    const visit=await issue<Visit>('floor/checks',{items})
    notify('巡架点数已登记',visit.issues+' 项待核 · 待补 '+visit.gap)
    emit('saved',visit.batch)
  },true)
}
</script>

<template>
  <Modal size="xl" title="巡架点数" :subtitle="record.name+' · 按现场实物点数。未核价时可留空。'"
    :pending="working" :error="reason" :disabled="!rows.length" submit="登记巡架" @close="emit('close')" @submit="submit">
    <div class="stack">
      <ProductLookup repeated all placeholder="追加巡架商品" @select="add"/>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr><th>商品</th><th>实查货位</th><th class="num">现场数量</th><th class="num">签价 · {{currency}}</th><th>其他情况</th><th/></tr></thead>
          <tbody><tr v-for="(r,i) in rows" :key="i">
            <td>{{r.name}}<p class="subtle">{{r.sku}}</p></td>
            <td><select :aria-label="'货位 '+r.name" v-model="r.fixture">
              <option v-for="s in fixtures" :key="s.code" :value="s.code">{{s.code}} · {{s.name}}</option>
            </select></td>
            <td class="num"><input type="number" class="qty-field" min="0" required v-model="r.units" :aria-label="'实数 '+r.name"></td>
            <td class="num"><input type="number" class="qty-field" :step="amountStep(currency)" v-model="r.label" :aria-label="'签价 '+r.name"></td>
            <td><input class="text-field" placeholder="自动研判" :aria-label="'其他情况 '+r.name" v-model.trim="r.issue"></td>
            <td><button type="button" class="btn-icon" :aria-label="'撤行 '+r.name" @click="rows.splice(i,1)"><X :size="15"/></button></td>
          </tr></tbody>
        </table>
        <p v-if="!rows.length" class="pad subtle">请选择现场商品，可将多处货架合在一批登记。</p>
      </div>
    </div>
  </Modal>
</template>
