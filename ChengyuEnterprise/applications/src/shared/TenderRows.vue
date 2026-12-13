<script setup lang="ts">
import { computed } from 'vue'
import { Plus,X } from 'lucide-vue-next'
import { type Part,fillRemaining,paymentLine,prepare } from '@/core/tenders'
import { payments } from '@/core/labels'
import { type Currency,money,amountStep } from '@/core/format'
const rows=defineModel<Part[]>({required:true})
const props=defineProps<{unit:Currency;due:number;allowBalance?:boolean;allowChange?:boolean;balance?:number}>()
const methods=computed(()=>['cash','wallet','card','gift',...(props.allowBalance?['balance']:[])])
const tender=computed(()=>prepare(rows.value,props.unit,props.due))
function add() {
  const taken=rows.value.map(row=>row.method)
  const method=methods.value.find(m=>!taken.includes(m))||'wallet'
  rows.value.push(paymentLine(method,tender.value.missing,props.unit))
}
</script>

<template>
  <div class="stack">
    <div class="row-between">
      <h3>收款明细</h3>
      <button type="button" class="btn-link" @click="add"><Plus :size="16"/>组合收款</button>
    </div>
    <div v-for="(part,i) in rows" :key="i" class="payment-line">
      <select v-model="part.method" :aria-label="'第'+(i+1)+'笔收款方式'">
        <option v-for="code in methods" :value="code" :key="code">{{ payments[code] }}</option>
      </select>
      <div class="unit-input">
        <input type="number" :aria-label="'第'+(i+1)+'笔实收'" v-model="part.amount" :min="0" :step="amountStep(unit)"
          required @focus="($event.target as HTMLInputElement).select()">
        <button type="button" class="btn-link" @click="fillRemaining(rows,i,due,unit)">补足</button>
      </div>
      <button type="button" v-if="rows.length>1" class="btn-icon" :aria-label="'移除第'+(i+1)+'笔收款'" @click="rows.splice(i,1)">
        <X :size="16"/>
      </button>
      <input v-if="part.method!=='cash'&&part.method!=='balance'" type="text" class="ref" v-model.trim="part.reference"
        :aria-label="'第'+(i+1)+'笔流水号'" placeholder="渠道流水号或卡号">
      <span class="ref gloss" v-if="part.method==='balance'&&balance!=null">可用余额 {{ money(balance,unit,true) }}</span>
    </div>
    <div class="row-between">
      <span>合计收取 <strong>{{ money(tender.collected,unit) }}</strong></span>
      <span v-if="tender.missing" class="warning">待收 {{ money(tender.missing,unit) }}</span>
      <span v-else-if="allowChange&&tender.cash>=tender.change">找零 <strong class="price">{{ money(tender.change,unit) }}</strong></span>
      <span v-else-if="tender.change" class="warning">多收 {{ money(tender.change,unit) }}</span>
      <span class="tag green" v-else>金额相符</span>
    </div>
  </div>
</template>

<style scoped>
.payment-line { display:grid; grid-template-columns:minmax(100px,.85fr) minmax(120px,1.25fr) 30px; gap:8px; align-items:center }
.payment-line>* { min-width:0 }
.payment-line .ref { grid-column:1/3 }
.payment-line input[type=number] { font-weight:700; font-variant-numeric:tabular-nums }
.unit-input .btn-link { white-space:nowrap; padding-right:8px; font-size:12px }
</style>
