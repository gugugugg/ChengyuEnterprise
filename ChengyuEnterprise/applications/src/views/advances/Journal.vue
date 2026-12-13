<script setup lang="ts">
import { computed, ref } from 'vue'
import { CloudUpload } from 'lucide-vue-next'
import { titles, type Entry } from '@/core/advances'
import { serialStates, type Mail } from '@/core/aftercare'
import { issue, current, shortName } from '@/core/district'
import { online, currency, shopId } from '@/core/station'
import { money, stamp } from '@/core/format'
import { useAction, notify } from '@/core/notices'
import { useList } from '@/core/lists'
import StateTag from '@/shared/StateTag.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import RecordSet from '@/shared/RecordSet.vue'

defineEmits<{open:[id:string]}>()
const {perform,working}=useAction()
const kind=ref('')
const party=ref('')
const start=ref('')
const end=ref('')
const voucher=ref('')
const id=ref('')
const criteria=current(()=>({
  kind:kind.value,party:party.value,from:start.value,through:end.value,voucher:voucher.value,agreement:id.value,
}))
const ledger=useList<Entry>('agency/entries',criteria)
const totals=computed(()=>{
  const records=(ledger.data.value as {totals?:{amount:number;entries:number;confirmed:number}[]})?.totals||[]
  return records.reduce((s,t)=>({
    posted:s.posted+t.entries,sent:s.sent+t.confirmed,
  }),{posted:0,sent:0})
})
function send(entry:Entry) {
  perform(async()=>{
    const mail=await issue<Mail>('agency/mail/'+entry.post+'/deliver')
    if (mail.status==='sent') notify('已登记到地区账',mail.number)
    else notify('地区未收件',mail.comments,'notice')
    await ledger.refresh()
  })
}
defineExpose({reload:ledger.refresh})
</script>

<template>
  <div class="tools">
    <select aria-label="入账项目" v-model="kind">
      <option value="">全部项目</option><option v-for="(name,k) of titles" :key="k" :value="k">{{name}}</option>
    </select>
    <ShopSelect v-model="party" label="往来门店" empty="全部往来门店" :except="shopId" :currency="currency"/>
    <input placeholder="清算单号" v-model.lazy.trim="id">
    <input placeholder="本店凭证号" v-model.lazy.trim="voucher">
    <input type="date" aria-label="记账起日" v-model="start">至
    <input type="date" aria-label="记账止日" v-model="end">
  </div>
  <div class="paper-control">
    <span>本店凭证 {{totals.posted}} 张，已送达 {{totals.sent}} 张</span>
    <span v-if="totals.sent!==totals.posted" class="warning">{{totals.posted-totals.sent}} 张待传</span>
  </div>
  <RecordSet :source="ledger" label="本店没有相应的垫付款凭证">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr>
          <th>营业日</th><th>清算单 / 凭证号</th><th>往来方</th><th>项目</th><th class="num">结算额</th>
          <th>经办</th><th>记账</th><th>递送</th><th class="stick">操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="r in items" :key="r.voucher">
            <td class="nowrap">{{r.business_day}}</td>
            <td>
              <button class="stub-number" @click="$emit('open',r.agreement)" :disabled="!online">{{r.agreement}}</button>
              <span class="aux mono">{{r.voucher}}</span>
            </td>
            <td class="nowrap">{{shortName(r.party)}}</td>
            <td class="nowrap">{{titles[r.kind]}}</td><td class="num">{{money(r.amount,r.currency,true)}}</td>
            <td>{{r.operator}}</td><td><StateTag :value="r.status"/></td>
            <td>
              <StateTag :value="r.status_delivery" :terms="serialStates"/>
              <small class="aux">{{r.comments||stamp(r.sent_at)}}</small>
            </td>
            <td class="stick">
              <button class="btn btn-small" v-if="r.status_delivery!=='sent'" :disabled="working||!online" @click="send(r)">
                <CloudUpload :size="15"/>补送
              </button>
              <span v-else class="gloss">{{r.sends}} 次</span>
            </td>
          </tr>
        </tbody>
      </table>
    </template>
  </RecordSet>
</template>
