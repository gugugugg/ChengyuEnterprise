<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowUpRight, BookMarked, FileSearch2 } from 'lucide-vue-next'
import { books, current, type Book } from '@/core/district'
import { shopId, stores, currency } from '@/core/station'
import { money, numeric, qty, stamp } from '@/core/format'
import { useList } from '@/core/lists'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import Extract from './Extract.vue'
import Associated from './Associated.vue'

interface Stub {
  id:string
  label?:string
  day?:string
  tag:string
  amount:number
  refunded?:number
  points?:number
  available_milli?:number
  operator?:string
  recent?:string
  reference?:string
  state?:string
}

const props=defineProps<{initial:{book:string;home:string;ref:string}}>()
const home=ref(props.initial.home||shopId.value)
const book=ref<Book>((props.initial.book||'sales') as Book)
const unit=computed(()=>stores.value.find(s=>s.id===home.value)?.currency||currency.value)
const selected=ref(props.initial.ref)
const linked=ref<string|null>(null)
const kind=ref<'accounts'|'supply'>('accounts')
const labels:Record<Book,string[]>={
  sales:['小票或会员号','销售小票','收银员','已退','实收'],
  inventory:['货号或货位','仓库货号','货类','可售','成本'],
  club:['会员号或姓名','会员','级别','积分','余额'],
  ledger:['凭证号或原单号','记账凭证','状态','原单','借方'],
}
const columns=computed(()=>labels[book.value])
const summary=current(()=>({home:home.value,book:book.value}))
const data=useList<Stub>('agency/search',summary)
const manual=ref('')
watch(book,()=>{
  data.search.value=''
  data.find()
  manual.value=''
})
function cross(key:string,source:'accounts'|'supply') {
  kind.value=source
  linked.value=key
}
function open(id:string,store:string) {
  linked.value=null
  home.value=store
  book.value=kind.value==='accounts'?'ledger':'inventory'
  selected.value=id
}
defineExpose({reload:data.refresh})
</script>

<template>
  <div>
    <div class="tools">
      <ShopSelect label="原营业店" v-model="home"/>
      <select v-model="book" aria-label="调阅分类">
        <option v-for="b of books" :key="b.code" :value="b.code">{{b.name}}</option>
      </select>
      <SearchInput v-model="data.search.value" :placeholder="columns[0]" @submit="data.find"/>
      <button class="btn" @click="cross('',book==='inventory'?'supply':'accounts')">
        <FileSearch2 :size="15"/>{{book==='inventory'?'各仓供货':'联查凭证'}}
      </button>
    </div>
    <form class="paper-control" @submit.prevent="selected=manual">
      <span class="gloss">按营业店查询已接管的地区记录，或直接调门店原件。</span>
      <div class="row-tight">
        <input v-model.trim="manual" :placeholder="columns[1]+'号'" aria-label="已知编号" required>
        <button class="btn-link"><BookMarked :size="15"/>按号调阅</button>
      </div>
    </form>
    <RecordSet :source="data" label="没有相应的地区存根" hint="请核对查询条件、交接状态及主办通知。">
      <template #default="{items}">
        <table class="grid-table">
          <thead><tr>
            <th>{{columns[1]}}</th><th>{{columns[2]}}</th>
            <th :class="{num:book!=='ledger'}">{{columns[3]}}</th>
            <th class="num">{{columns[4]}} · {{unit}}</th><th>最近变动</th><th class="stick">调阅</th>
          </tr></thead>
          <tbody>
            <tr v-for="item of items" :key="item.id">
              <td>
                <button class="stub-number" @click="selected=item.id">{{item.id}}</button>
                <span class="aux">{{item.label}}</span>
              </td>
              <td>
                <StateTag v-if="book==='ledger'" :value="item.state||''" />
                <span v-else>{{item.operator||item.tag}}</span>
              </td>
              <td v-if="book==='sales'" class="num">{{money(item.refunded,unit)}}</td>
              <td v-else-if="book==='club'" class="num">{{numeric(item.points)}}</td>
              <td v-else-if="book==='inventory'" class="num">{{qty(item.available_milli)}}</td>
              <td v-else>
                <button v-if="item.reference" class="stub-number" @click="cross(item.reference,'accounts')">{{item.reference}}</button>
                <span v-else>—</span>
              </td>
              <td class="num"><strong>{{money(item.amount,unit)}}</strong></td>
              <td class="nowrap">{{stamp(item.recent)}}</td>
              <td class="stick">
                <div class="actions">
                  <button v-if="book==='inventory'" class="btn-link" @click="cross(item.id,'supply')">查仓</button>
                  <button v-if="book==='sales'" class="btn-link" @click="cross(item.id,'accounts')">联查</button>
                  <button class="btn btn-small" @click="selected=item.id">对照<ArrowUpRight :size="14"/></button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </template>
    </RecordSet>
    <Extract v-if="selected" :book="book" :home="home" :code="selected" :unit="unit" @close="selected=''" />
    <Associated v-if="linked!==null" :kind="kind" :initial="linked" @close="linked=null" @open="open" />
  </div>
</template>
