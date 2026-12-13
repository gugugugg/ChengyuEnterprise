<script setup lang="ts">
import { computed,ref } from 'vue'
import { Plus,Trash2 } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { post } from '@/core/rpc'
import { type Account,type VoucherDetail,type JournalRow,accountName } from '@/core/finance'
import { storeForm } from '@/core/catalog'
import { amountStep,fromMinor,money,toMinor } from '@/core/format'
import { today,shop,currency } from '@/core/station'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{source?:VoucherDetail}>()
const emit=defineEmits<{close:[];saved:[receipt:VoucherDetail]}>()
const {data:accounts,error,loading,refresh}=useRead<Account[]>('finance/accounts',{active:1})
const {working,perform,reason}=useAction()
const date=ref(today.value)
const memo=ref(props.source?.memo||'')
const reference=ref('')
const showExtra=ref(!!props.source?.lines.some(l=>l.dimension||l.counterpart))
let seq=0
function line(seed?:JournalRow) {
  return {
    key:++seq,account:seed?.account||'',memo:seed?.memo||'',
    debit:seed?.debit?fromMinor(seed.debit,currency.value):'',
    credit:seed?.credit?fromMinor(seed.credit,currency.value):'',
    dimension:seed?.dimension||'',counterpart:seed?.counterpart||'',
  }
}
const rows=ref(props.source?props.source.lines.map(line):[line(),line()])
const entries=computed(()=>rows.value.map(r=>({
  account:r.account,memo:r.memo.trim()||memo.value.trim(),
  debit:toMinor(r.debit,currency.value),credit:toMinor(r.credit,currency.value),
  dimension:r.dimension.trim()||undefined,counterpart:r.counterpart.trim()||undefined,
})))
const debit=computed(()=>entries.value.reduce((s,r)=>s+r.debit,0))
const credit=computed(()=>entries.value.reduce((s,r)=>s+r.credit,0))
const gap=computed(()=>debit.value-credit.value)
function balance() {
  const next=rows.value.slice().reverse().find(r=>!r.debit&&!r.credit)||line()
  if (!rows.value.includes(next)) rows.value.push(next)
  next[gap.value>0?'credit':'debit']=fromMinor(Math.abs(gap.value),currency.value)
}
function save() {
  perform(async()=>{
    const result=await post<VoucherDetail>('finance/vouchers',{
      ...storeForm(),date:date.value,memo:memo.value,ref:reference.value||undefined,lines:entries.value,
    })
    notify('草稿已保存',result.id)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal :title="source?'复制录入':'录入凭证'" :subtitle="shop.name+' · '+currency" size="xl" submit="保存草稿"
    :pending="working" :disabled="!!gap||!debit||!memo.trim()||!!error" :error="reason" @submit="save" @close="emit('close')">
    <div class="stack-wide">
      <div class="form-grid three">
        <label class="field"><span class="required">营业日</span><input type="date" v-model="date" required></label>
        <label class="field"><span class="required">凭证摘要</span><input v-model.trim="memo" autofocus required></label>
        <label class="field">关联单据<input v-model.trim="reference"></label>
      </div>
      <div class="row-between wrap">
        <label class="option"><input type="checkbox" v-model="showExtra">显示核算维度和往来对象</label>
        <button class="btn" type="button" @click="rows.push(line())"><Plus :size="15"/>增加分录</button>
      </div>
      <AsyncState :error="error" :loading="loading" @retry="refresh">
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr>
              <th>行</th><th>科目</th><th>摘要</th><th v-if="showExtra">维度 / 往来对象</th>
              <th class="num">借方</th><th class="num">贷方</th><th></th>
            </tr></thead>
            <tbody>
              <tr v-for="(r,i) in rows" :key="r.key">
                <td>{{ i+1 }}</td>
                <td><select v-model="r.account" required :aria-label="'第'+(i+1)+'行科目'">
                  <option value="">选择科目</option>
                  <option v-for="a in accounts" :key="a.code" :value="a.code">{{ accountName(a) }}</option>
                </select></td>
                <td><input class="text-field" v-model="r.memo" :placeholder="memo||'同凭证摘要'" :aria-label="'第'+(i+1)+'行摘要'"></td>
                <td v-if="showExtra">
                  <div class="stack-tight">
                    <input class="text-field" v-model="r.dimension" placeholder="核算维度">
                    <input class="text-field" v-model="r.counterpart" placeholder="往来对象">
                  </div>
                </td>
                <td class="num">
                  <input type="number" class="qty-field" v-model="r.debit" :step="amountStep(currency)" min="0" :required="!r.credit"
                    @input="r.credit=''" :aria-label="'第'+(i+1)+'行借方'">
                </td>
                <td class="num">
                  <input type="number" class="qty-field" v-model="r.credit" :step="amountStep(currency)" min="0" :required="!r.debit"
                    @input="r.debit=''" :aria-label="'第'+(i+1)+'行贷方'">
                </td>
                <td class="fit"><button type="button" class="btn-icon" aria-label="移除分录" :disabled="rows.length<=2" @click="rows.splice(i,1)"><Trash2 :size="15"/></button></td>
              </tr>
            </tbody>
            <tfoot><tr>
              <td :colspan="showExtra?4:3">合计</td><td class="num">{{ money(debit,currency) }}</td><td class="num">{{ money(credit,currency) }}</td><td/>
            </tr></tfoot>
          </table>
        </div>
      </AsyncState>
      <div class="row-between" v-if="gap">
        <span class="warning">{{ gap>0?'贷方':'借方' }}尚差 {{ money(Math.abs(gap),currency,true) }}</span>
        <button type="button" class="btn-link" @click="balance">补齐差额</button>
      </div>
      <p class="gloss">保存草稿后可复核记账。</p>
    </div>
  </Modal>
</template>

<style scoped>
.grid-table select { max-width:185px }
.grid-table .qty-field { min-width:100px; width:100% }
.grid-table td { padding-inline:8px }
</style>
