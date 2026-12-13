<script setup lang="ts">
import { reactive } from 'vue'
import { currency } from '@/core/station'
import { amountStep, money, toMinor } from '@/core/format'
import { measures, position, type Reading } from '@/core/rail'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{row:Reading;pending:boolean;error:string}>()
const emit=defineEmits<{close:[];save:[object]}>()
const input=reactive({
  sku:'',title:'',barcode:'',price:'',alternate:'',visible:true,unit:props.row.expected.unit,memo:'',
})
function complete(){
  const record=input.visible?{
    ...input,price:toMinor(input.price,currency.value),alternate:toMinor(input.alternate,currency.value),
  }:{visible:false,memo:input.memo}
  emit('save',{items:[{address:props.row.address,...record}]})
}
</script>

<template>
  <Modal :title="'抄签 '+position(row.address)" :subtitle="row.listed.name"
    submit="记录实物" :pending="pending" :error="error" @close="emit('close')" @submit="complete">
    <div class="stack">
      <p class="subtle">收银档案 {{row.sku}} · {{money(row.listed.price,currency,true)}}</p>
      <label class="row-tight"><input type="checkbox" v-model="input.visible">签面可见</label>
      <div class="form-grid" v-if="input.visible">
        <label class="field"><span>实物条码</span><input v-model.trim="input.barcode" autofocus></label>
        <label class="field"><span>牌面货号</span><input v-model.trim="input.sku" required></label>
        <label class="field"><span>牌面品名</span><input v-model.trim="input.title"></label>
        <label class="field"><span>计价单位</span>
          <select v-model="input.unit">
            <option v-for="(label,key) in measures" :key="key" :value="key">{{label}}</option>
          </select>
        </label>
        <label class="field"><span>牌面价格</span>
          <input type="number" min="0" :step="amountStep(currency)" required v-model="input.price">
        </label>
        <label class="field"><span>副栏价格</span>
          <input type="number" min="0" :step="amountStep(currency)" v-model="input.alternate" placeholder="未标可留空">
        </label>
      </div>
      <label class="field"><span>现场记录</span><input v-model.trim="input.memo"></label>
    </div>
    <template #leading>
      <button type="button" class="btn" :disabled="pending"
        @click="emit('save',{items:[{address:row.address,machine:true,memo:input.memo}]})">改用实显回读</button>
    </template>
  </Modal>
</template>
