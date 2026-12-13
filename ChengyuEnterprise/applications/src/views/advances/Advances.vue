<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowUpRight, Plus, RefreshCw } from 'lucide-vue-next'
import { current } from '@/core/district'
import { states, pairName, type Deal } from '@/core/advances'
import { today, currency, online, shop, storeShort } from '@/core/station'
import { money, percent, stamp } from '@/core/format'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import Start from './Start.vue'
import DealFile from './DealFile.vue'
import Offset from './Offset.vue'
import Journal from './Journal.vue'

const jump=useJump()
const open=ref(jump.read('id'))
const panel=ref(online.value?jump.read('tab','ours'):'entries')
const origin=ref('')
const receiver=ref('')
const state=ref('')
const start=ref('')
const end=ref('')
const application=ref(jump.read('application'))
const creating=ref(false)
const journal=ref<InstanceType<typeof Journal>>()
const offset=ref<InstanceType<typeof Offset>>()
const ledger=computed(()=>['ours','all'].includes(panel.value))
const papers=useList<Deal>('agency/agreements',current(()=>({
  region:panel.value==='all'?1:undefined,status:state.value,
  origin:origin.value,beneficiary:receiver.value,from:start.value,to:end.value,application:application.value,
})),{enabled:ledger})
watch(online,up=>{
  if (!up) panel.value='entries'
})
function reload() {
  if (ledger.value) return papers.refresh()
  if (panel.value==='entries') return journal.value?.reload()
  return offset.value?.reload()
}
function reset() {
  application.value=state.value=origin.value=receiver.value=start.value=end.value=''
  jump.consume('application')
}
function created(row:Deal) {
  creating.value=false
  reset()
  panel.value='ours'
  open.value=row.id
  papers.page.value=1
  papers.refresh()
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>退货垫付清算</h1><p>{{storeShort(shop)}}　/　{{today}}　·　{{currency}} 店间往来</p></div>
      <div class="actions">
        <button class="btn" @click="reload"><RefreshCw :size="15"/>刷新</button>
        <button class="btn-primary" @click="creating=true" :disabled="!online"><Plus :size="16"/>新建清算单</button>
      </div>
    </header>
    <section class="surface">
      <nav class="tabs">
        <button v-for="[k,name] in [['ours','本店清算单'],['all','全部清算单'],['entries','记账与回执'],['aging','账龄与核对']]"
            :key="k" :aria-pressed="panel===k" :disabled="!online&&k!=='entries'" @click="panel=k">{{name}}</button>
      </nav>
      <template v-if="ledger">
        <div class="tools">
          <ShopSelect v-model="origin" label="销售店" empty="全部销售店"/>
          <ShopSelect v-model="receiver" label="受理店" empty="全部受理店"/>
          <select v-model="state" aria-label="清算进度">
            <option value="">全部进度</option>
            <option v-for="([name],k) in states" :key="k" :value="k">{{name}}</option>
          </select>
          <input type="date" v-model="start" aria-label="清算期始">至
          <input type="date" v-model="end" aria-label="清算期末">
          <input v-model.lazy.trim="application" placeholder="联办申请号">
          <button class="btn-link" @click="reset">清除条件</button>
        </div>
        <RecordSet :source="papers" label="没有相应的清算单" hint="已实付并送达地区的异店退款可按期间编制清算单。">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr>
                <th>清算单</th><th>销售店 → 受理店</th><th>进度</th><th class="num">实付退款</th>
                <th class="num">留存成本</th><th class="num">手续费</th><th class="num">应拨</th><th>制单</th><th class="stick">办理</th>
              </tr></thead>
              <tbody>
                <tr v-for="r in items" :key="r.id">
                  <td>
                    <button class="btn-link nowrap" @click="open=r.id">{{r.title}}</button>
                    <span class="aux mono">{{r.id}}</span>
                  </td>
                  <td class="nowrap">
                    {{pairName(r)}}<span class="aux">{{r.start_date}}{{r.through!==r.start_date?' 至 '+r.through:''}} · {{r.sources}} 笔</span>
                  </td>
                  <td>
                    <StateTag :terms="states" :value="r.status"/><span class="aux">凭证 {{r.posted}} / 4</span>
                  </td>
                  <td class="num">{{money(r.amount,r.currency)}}</td>
                  <td class="num">{{money(r.goods,r.currency)}}</td>
                  <td class="num">{{money(r.commission,r.currency)}}<span class="aux">{{percent(r.daily_rate)}}</span></td>
                  <td class="num"><strong>{{money(r.payable,r.currency,true)}}</strong><span class="aux">{{r.currency}}</span></td>
                  <td class="nowrap">{{r.maker}}<span class="aux">{{stamp(r.opened)}}</span></td>
                  <td class="stick"><button class="btn btn-small" @click="open=r.id">查看<ArrowUpRight :size="14"/></button></td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <Journal v-else-if="panel==='entries'" ref="journal" @open="id=>open=id"/>
      <Offset v-else ref="offset" @open="id=>open=id"/>
    </section>
    <Start v-if="creating" @close="creating=false" @created="created"/>
    <DealFile v-if="open" :key="open" :code="open" @close="open='';jump.consume('id')" @changed="reload"/>
  </section>
</template>
