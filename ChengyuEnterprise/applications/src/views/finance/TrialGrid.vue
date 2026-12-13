<script setup lang="ts">
import { computed } from 'vue'
import { type Currency,money } from '@/core/format'
import { type AccountBalance,totals } from '@/core/finance'
import { printSheets } from '@/core/paper'
import { saveSheet } from '@/core/export'
import { fromMinor } from '@/core/format'

const props=defineProps<{lines:AccountBalance[];unit:Currency;interactive?:boolean}>()
defineEmits<{open:[code:string]}>()
const total=computed(()=>totals(props.lines))
const fmt=(n:number)=>money(n,props.unit)
const balance=(n:number)=>n?(n>0?'借 ':'贷 ')+fmt(Math.abs(n)):'平'
function exportTable(title:string,meta:string[],print=false) {
  const columns=['科目编码','科目名称','期初方向','期初余额','本期借方','本期贷方','期末方向','期末余额']
  const unit=props.unit
  const fmt=(n:number)=>fromMinor(Math.abs(n),unit)
  const normal=(v:number)=>v>0?'借':v<0?'贷':'平'
  const rows=[...props.lines,{...total.value,account:'',title:'合计'}].map(row=>[
    row.account,row.title,normal(row.open_amount),fmt(row.open_amount),fmt(row.debit),fmt(row.credit),normal(row.balance),fmt(row.balance),
  ])
  if (print) printSheets({title,meta,columns,rows})
  else saveSheet(title,columns,rows)
}
defineExpose({exportTable})
</script>

<template>
  <div class="grid-wrap line" v-if="lines.length">
    <table class="grid-table">
      <thead><tr><th>科目</th><th class="num">期初余额</th><th class="num">借方发生</th><th class="num">贷方发生</th><th class="num">期末余额</th></tr></thead>
      <tbody><tr v-for="l in lines" :key="l.account">
        <td>
          <button v-if="interactive" class="btn-link nowrap" @click="$emit('open',l.account)">{{ l.title }}</button>
          <span v-else>{{ l.title }}</span>
          <span class="aux">{{ l.account }}</span>
        </td>
        <td class="num">{{ balance(l.open_amount) }}</td><td class="num">{{ fmt(l.debit) }}</td>
        <td class="num">{{ fmt(l.credit) }}</td><td class="num weight">{{ balance(l.balance) }}</td>
      </tr></tbody>
      <tfoot><tr>
        <td>合计</td><td class="num">{{ balance(total.open_amount) }}</td>
        <td class="num">{{ fmt(total.debit) }}</td><td class="num">{{ fmt(total.credit) }}</td>
        <td class="num">{{ balance(total.balance) }}</td>
      </tr></tfoot>
    </table>
  </div>
  <p class="gloss" v-else>本期尚无科目发生额。</p>
</template>
