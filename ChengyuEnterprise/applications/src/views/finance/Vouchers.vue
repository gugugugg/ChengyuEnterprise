<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { Plus,RefreshCw } from 'lucide-vue-next'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import { type Voucher,type VoucherDetail,kindName,originName,kinds,origins,voucherStates,voucherColumns } from '@/core/finance'
import { storeQuery } from '@/core/catalog'
import { currency,shop,today } from '@/core/station'
import { money,stamp } from '@/core/format'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DocRef from '@/shared/DocRef.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Download from '@/shared/Download.vue'
import VoucherPanel from './VoucherPanel.vue'
import VoucherForm from './VoucherForm.vue'

const {read,consume}=useJump()
const selected=ref(read('id'))
const kind=ref(read('kind'))
const state=ref(read('status'))
const origin=ref('')
const date=ref(read('date'))
const editing=ref(false)
const source=shallowRef<VoucherDetail>()
const list=useList<Voucher>('finance/vouchers',()=>({
  ...storeQuery(),date:date.value,kind:kind.value,origin:origin.value,status:state.value,
}))
if (read('q')) {
  list.search.value=read('q')
  list.find()
}
function create(r?:VoucherDetail) {
  source.value=r
  editing.value=true
}
function close() {
  selected.value=''
  if (read('id')) consume('id')
}
function reset() {
  list.search.value=kind.value=origin.value=date.value=state.value=''
  list.find()
  consume('q','kind','status','date')
}
function saved(r:VoucherDetail) {
  editing.value=false
  selected.value=r.id
  reset()
  list.refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>记账凭证</h1><p>{{ shop.name }}　·　{{ currency }}</p></div>
      <div class="actions">
        <Download path="finance/vouchers" :columns="voucherColumns" :query="list.params.value" :file="'记账凭证_'+today"/>
        <button class="btn-primary" @click="create()"><Plus :size="16"/>录入凭证</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!state" @click="state=''">全部凭证</button>
        <button v-for="([label],key) in voucherStates" :key="key" :aria-pressed="state===key" @click="state=key">{{ label }}</button>
      </div>
      <div class="tools">
        <SearchInput v-model="list.search.value" @submit="list.find" placeholder="凭证号、关联单据或摘要"/>
        <select aria-label="来源" v-model="origin"><option value="">全部来源</option>
          <option v-for="(v,k) in origins" :key="k" :value="k">{{ v }}</option>
        </select>
        <select aria-label="类型" v-model="kind"><option value="">全部类型</option>
          <option v-for="(v,k) in kinds" :key="k" :value="k">{{ v }}</option>
        </select>
        <label class="field-inline">营业日<input type="date" v-model="date"></label>
        <button class="btn-link" @click="reset">清除</button>
        <button class="btn-icon push" @click="list.refresh" aria-label="刷新"><RefreshCw :size="16"/></button>
      </div>
      <RecordSet :source="list" scroll label="暂无符合条件的凭证" v-slot="{items}">
        <table class="grid-table">
          <thead><tr>
            <th>凭证号 / 营业日</th><th>摘要 / 原单</th><th>类型</th><th class="num">发生额</th>
            <th>经办人 / 制单时间</th><th>状态</th><th class="stick">操作</th>
          </tr></thead>
          <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.id">
            <td><DocRef :code="r.id"/><span class="aux">{{ r.business_date }}</span></td>
            <td><div class="weight main-item">{{ r.memo }}</div><span class="aux mono">{{ r.ref }}</span></td>
            <td>{{ kindName(r.kind) }}<span class="aux">{{ originName(r.origin) }}</span></td>
            <td class="num weight">{{ money(r.total,r.currency,true) }}</td>
            <td>{{ r.operator }}<span class="aux">{{ stamp(r.created_at) }}</span></td>
            <td><StateTag :value="r.status" :terms="voucherStates"/></td>
            <td class="stick fit"><button class="btn-link">{{ r.status==='draft'?'复核记账':'凭证详情' }}</button></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <VoucherPanel v-if="selected" :id="selected" :key="selected" can-copy @open="selected=$event"
      @copy="create" @close="close" @changed="list.refresh"/>
    <VoucherForm v-if="editing" :source="source" @close="editing=false" @saved="saved"/>
  </main>
</template>
