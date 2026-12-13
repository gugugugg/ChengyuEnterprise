<script setup lang="ts">
import { computed,ref } from 'vue'
import { Download,Printer } from 'lucide-vue-next'
import { type Account,type DetailedAccount,accountName } from '@/core/finance'
import { useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import { shopId,storeCurrency,storeName,today } from '@/core/station'
import { money,fromMinor } from '@/core/format'
import { printSheets } from '@/core/paper'
import { saveSheet } from '@/core/export'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import DateRange from '@/shared/DateRange.vue'
import DocRef from '@/shared/DocRef.vue'
import Pager from '@/shared/Pager.vue'

const props=defineProps<{store?:string;account:string;from:string;to:string;counterpart:string}>()
defineEmits<{close:[];voucher:[key:string]}>()
const location=props.store||shopId.value
const unit=computed(()=>storeCurrency(location))
const account=ref(props.account||'1001')
const entity=ref(props.counterpart||'')
const to=ref(props.to||today.value)
const from=ref(props.from||to.value.slice(0,7)+'-01')
const {data:chart}=useRead<Account[]>('finance/accounts')
const {data:r,loading,error,refresh}=useRead<DetailedAccount>('finance/statement',()=>({
  store_id:location,account:account.value,from:from.value,to:to.value,counterpart:entity.value,
}))
const {page,size,count,portion}=useRows(()=>r.value?.lines||[])
function save(data:DetailedAccount,print=false) {
  const columns=['日期','凭证编号','摘要','往来对象','借方','贷方','余额']
  const value=(n:number)=>fromMinor(n,unit.value)
  const rows=[
    [data.from,'','期初余额','','','',value(data.opening)],
    ...data.lines.map(line=>[line.business_date,line.voucher_id,line.memo,line.counterpart,value(line.debit),value(line.credit),value(line.balance)]),
    [data.to,'','期末余额','','','',value(data.closing)],
  ]
  const title='科目明细账　'+data.account+'　'+data.title
  if (print) printSheets({title,columns,rows,meta:[storeName(location)+'　'+unit.value+'　'+(entity.value||'全部往来对象')]})
  else saveSheet(title+'_'+data.to,columns,rows)
}
</script>

<template>
  <Modal size="xl" title="科目明细账" :subtitle="storeName(location)+' · '+unit" @close="$emit('close')">
    <section class="stack">
      <div class="row-tight wrap">
        <select v-model="account" aria-label="科目" @change="page=1">
          <option v-for="a in chart" :value="a.code" :key="a.code">{{ accountName(a) }}</option>
        </select>
        <input placeholder="往来对象" v-model.trim="entity">
        <DateRange v-model:from="from" v-model:to="to"/>
      </div>
      <AsyncState :loading :error @retry="refresh">
        <template v-if="r">
          <dl class="ribbon">
            <div><dt>期初余额</dt><dd>{{ money(r.opening,unit) }}</dd></div>
            <div><dt>本期借方</dt><dd>{{ money(r.lines.reduce((n,row)=>n+row.debit,0),unit) }}</dd></div>
            <div><dt>本期贷方</dt><dd>{{ money(r.lines.reduce((n,row)=>n+row.credit,0),unit) }}</dd></div>
            <div><dt>期末余额</dt><dd>{{ money(r.closing,unit) }}</dd></div>
          </dl>
          <div v-if="count" class="surface">
            <div class="grid-wrap">
              <table class="grid-table">
                <thead><tr>
                  <th>凭证 / 营业日</th><th>摘要</th><th>往来对象</th>
                  <th class="num">借方</th><th class="num">贷方</th><th class="num">余额</th>
                </tr></thead>
                <tbody><tr v-for="entry in portion" :key="entry.id">
                  <td>
                    <DocRef :code="entry.voucher_id" link @open="$emit('voucher',entry.voucher_id)"/>
                    <span class="aux">{{ entry.business_date }}</span>
                  </td>
                  <td>{{ entry.memo }}<span class="aux">{{ entry.ref }}</span></td>
                  <td>{{ entry.counterpart||'—' }}</td>
                  <td class="num">{{ entry.debit?money(entry.debit,unit):'—' }}</td>
                  <td class="num">{{ entry.credit?money(entry.credit,unit):'—' }}</td>
                  <td class="num weight">{{ money(entry.balance,unit) }}</td>
                </tr></tbody>
              </table>
            </div>
            <Pager v-model="page" v-model:size="size" :total="count" compact/>
          </div>
          <div v-else class="empty-state">所选期间无发生额</div>
        </template>
      </AsyncState>
    </section>
    <template #actions>
      <button class="btn" v-if="r" @click="save(r,true)"><Printer :size="16"/>打印</button>
      <button class="btn-primary" v-if="r" @click="save(r)"><Download :size="16"/>导出明细账</button>
    </template>
  </Modal>
</template>
