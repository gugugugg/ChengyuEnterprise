<script setup lang="ts">
import { ref } from 'vue'
import { Plus, RefreshCw } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { money, fromMinor } from '@/core/format'
import { today } from '@/core/station'
import type { ColumnSpec } from '@/core/export'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Download from '@/shared/Download.vue'
import { purchasingRoute } from '../stock/stock'
import { type Vendor, vendorStates } from './purchase'
import VendorCard from './VendorCard.vue'
import VendorEdit from './VendorEdit.vue'

const {read,consume}=useJump()
const state=ref('')
const grade=ref('')
const region=ref('')
const selected=ref(read('id'))
const creating=ref(false)
const feed=useList<Vendor>('suppliers',()=>({status:state.value,grade:grade.value,region:region.value}))
const columns:ColumnSpec<Vendor>[]=[
  ['供应商编码',r=>r.id],['名称',r=>r.name],['区域',r=>r.region],['地址',r=>r.address],
  ['联系人',r=>r.contact],['电话',r=>r.phone],['税号',r=>r.tax_no],['等级',r=>r.grade],
  ['币种',r=>r.currency],['起订金额',r=>fromMinor(r.minimum_order,r.currency)],
  ['免运费门槛',r=>fromMinor(r.freight_threshold,r.currency)],['账期(天)',r=>r.terms],
  ['供货期(天)',r=>r.lead_days],['状态',r=>vendorStates[r.status]?.[0]||r.status],
]
function created(vendor:Vendor) {
  creating.value=false
  selected.value=vendor.id
  feed.refresh()
}
function close() {
  selected.value=''
  if (read('id')) consume('id')
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>供应商</h1><p>供货资料、采购协议与交期表现</p></div>
      <div class="actions">
        <Download path="suppliers" :query="feed.params.value" :columns="columns" :file="'供应商_'+today"/>
        <button class="btn-primary" @click="creating=true"><Plus :size="16"/>新增供应商</button>
      </div>
    </header>
    <section class="surface">
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="供应商、编码、联系人或电话" @submit="feed.find"/>
        <select v-model="state" aria-label="供应状态">
          <option value="">全部状态</option>
          <option v-for="([label],code) in vendorStates" :key="code" :value="code">{{ label }}</option>
        </select>
        <select v-model="grade" aria-label="供应商等级">
          <option value="">全部等级</option>
          <option v-for="letter in ['A','B','C','D']" :key="letter" :value="letter">{{ letter }} 级</option>
        </select>
        <input v-model.trim="region" placeholder="所属区域" aria-label="所属区域">
        <button class="btn-icon push" aria-label="刷新" @click="feed.refresh"><RefreshCw :size="16"/></button>
      </div>
      <RecordSet :source="feed" scroll v-slot="{items}">
        <table class="grid-table">
          <thead><tr><th>供应商 / 编码</th><th>区域</th><th>联系人 / 电话</th><th>等级</th>
            <th>供货期</th><th>账期</th><th class="num">起订金额</th><th>状态</th><th class="stick">操作</th></tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.id">
              <td><div class="main-item">{{ r.name }}</div><span class="aux"><DocRef :code="r.id" label="供应商编码"/></span></td>
              <td class="nowrap">{{ r.region || '—' }}</td>
              <td>{{ r.contact }}<span class="aux nowrap">{{ r.phone }}</span></td>
              <td>{{ r.grade }}</td>
              <td class="nowrap">{{ r.lead_days }} 天</td>
              <td class="nowrap">{{ r.terms }} 天</td>
              <td class="num">{{ money(r.minimum_order,r.currency) }}<span class="aux">{{ r.currency }}</span></td>
              <td><StateTag :value="r.status" :terms="vendorStates"/></td>
              <td class="stick fit">
                <div class="row-buttons" @click.stop>
                  <button class="btn-link" @click="selected=r.id">档案</button>
                  <RouterLink v-if="r.status==='active'" class="btn-link" :to="{path:purchasingRoute(),query:{new:1,vendor:r.id}}">开单</RouterLink>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <VendorEdit v-if="creating" @saved="created" @close="creating=false"/>
    <VendorCard v-if="selected" :id="selected" @close="close" @changed="feed.refresh"/>
  </main>
</template>
