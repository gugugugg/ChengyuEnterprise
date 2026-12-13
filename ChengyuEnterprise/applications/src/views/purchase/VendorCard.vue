<script setup lang="ts">
import { computed,ref } from 'vue'
import { Pencil, Plus, ScrollText } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { doc, post } from '@/core/rpc'
import { money,percent,qty,stamp } from '@/core/format'
import { today,workstation } from '@/core/station'
import { useRows,contains } from '@/core/slice'
import { notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import Pager from '@/shared/Pager.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import { purchasingRoute } from '../stock/stock'
import { type Agreement, type VendorProfile, type Performance, vendorStates } from './purchase'
import VendorEdit from './VendorEdit.vue'
import AgreementForm from './AgreementForm.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const {data:vendor,loading,error,refresh}=useRead<VendorProfile>(doc('suppliers',props.id))
const metrics=useRead<Performance>(doc('suppliers',props.id,'performance'))
const po=computed(()=>metrics.data.value?.purchasing)
const editing=ref(false)
const creating=ref(false)
const copied=ref<Agreement>()
const selected=ref<Agreement>()
const search=ref('')
const showExpired=ref(false)
const rows=computed(()=>(vendor.value?.agreements||[]).filter(r=>
  (showExpired.value||r.end>=today.value)&&contains(search.value,r.id,r.sku,r.name),
))
const {page,size,count,portion}=useRows(rows,12)
function edited(data:VendorProfile) {
  vendor.value=data
  editing.value=false
  emit('changed')
}
async function remove() {
  await post(doc('agreements',selected.value!.id,'withdraw'))
  notify('该供货协议已撤回')
  refresh()
}
function add(source?:Agreement) {
  copied.value=source
  creating.value=true
}
function saved() {
  creating.value=false
  search.value=''
  page.value=1
  refresh()
}
</script>

<template>
  <Modal size="xl" drawer title="供应商档案" :subtitle="id" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="vendor" class="stack-wide">
        <div class="row-between wrap">
          <div class="row wrap">
            <h2>{{ vendor.name }}</h2>
            <StateTag :value="vendor.status" :terms="vendorStates"/>
            <span class="tag">{{ vendor.grade }} 级</span>
          </div>
          <button class="btn" @click="editing=true"><Pencil :size="15"/>编辑</button>
        </div>
        <dl class="detail-grid three">
          <div><dt>联系人</dt><dd>{{ vendor.contact }}</dd></div>
          <div><dt>联系电话</dt><dd>{{ vendor.phone }}</dd></div>
          <div><dt>区域</dt><dd>{{ vendor.region || '—' }}</dd></div>
          <div><dt>税号</dt><dd>{{ vendor.tax_no || '—' }}</dd></div>
          <div class="span-2"><dt>地址</dt><dd>{{ vendor.address || '—' }}</dd></div>
          <div><dt>常规交货</dt><dd>{{ vendor.lead_days }} 天</dd></div>
          <div><dt>结算条件</dt><dd>{{ vendor.currency }} · {{ vendor.terms }} 天</dd></div>
          <div><dt>主供商品</dt><dd>{{ vendor.products }} 个</dd></div>
          <div><dt>起订金额</dt><dd>{{ money(vendor.minimum_order,vendor.currency,true) }}</dd></div>
          <div><dt>免运费门槛</dt><dd>{{ money(vendor.freight_threshold,vendor.currency,true) }}</dd></div>
          <div><dt>上次更新</dt><dd>{{ stamp(vendor.updated_at) }}</dd></div>
        </dl>
        <AsyncState :loading="metrics.loading.value" :error="metrics.error.value" inline @retry="metrics.refresh">
          <dl class="ribbon metrics" v-if="po">
            <div><dt>采购金额</dt><dd>{{ money(po.ordered_value,vendor.currency) }}</dd></div>
            <div><dt>已收成本</dt><dd>{{ money(po.receipts,vendor.currency) }}</dd></div>
            <div><dt>按期交付率</dt><dd>{{ percent(po.on_time_bp) }}</dd></div>
            <div><dt>待收订单</dt><dd>{{ vendor.pending }}</dd></div>
            <div><dt>未销账退供</dt><dd>{{ money(vendor.unresolved,vendor.currency) }}</dd></div>
          </dl>
          <p class="gloss">
            历史采购 {{ po?.orders }} 单，已交付 {{ po?.delivered }} 单，逾期 {{ po?.late }} 单。
            退供 {{ metrics.data.value?.claims.claims }} 笔，累计 {{ money(metrics.data.value?.claims.amount,vendor.currency,true) }}。
          </p>
        </AsyncState>
        <div class="row-between wrap">
          <h3 class="row-tight"><ScrollText :size="17"/>供货协议</h3>
          <button class="btn-primary btn-small" @click="add()"><Plus :size="15"/>新增协议</button>
        </div>
        <div class="tools compact">
          <SearchInput v-model="search" placeholder="货号、商品或协议编号"/>
          <label class="option"><input v-model="showExpired" type="checkbox">含已过期</label>
        </div>
        <div v-if="count" class="grid-wrap line">
          <table class="grid-table small">
            <thead>
              <tr><th>商品</th><th>生效期</th><th class="num">起订量</th><th class="num">单价</th><th>包装</th>
                <th>交期</th><th>优先级</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in portion" :key="r.id">
                <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }} · {{ r.id }}</span></td>
                <td class="timestamp">
                  {{ r.start }} 至 {{ r.end }}
                  <span class="aux" v-if="r.start>today">未生效</span>
                  <span class="aux" v-else-if="r.end<today">已到期</span>
                </td>
                <td class="num">{{ qty(r.min_milli) }}</td>
                <td class="num weight">{{ money(r.price,vendor.currency,true) }}</td>
                <td>{{ r.pack }}</td><td>{{ r.delivery_days || vendor.lead_days }} 天</td><td>{{ r.priority }}</td>
                <td class="fit">
                  <div class="row-buttons">
                    <button class="btn-link" @click="add(r)">续签</button>
                    <button class="btn-link danger" @click="selected=r">撤回</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="notch">未找到匹配的供货协议。</p>
        <Pager v-if="count>size" v-model="page" v-model:size="size" :total="count" compact/>
      </div>
    </AsyncState>
    <template #actions>
      <RouterLink class="btn-link" :to="{path:purchasingRoute(),query:{supplier:id}}">本仓采购记录</RouterLink>
      <RouterLink
        v-if="workstation.role==='hq'" class="btn-link" :to="{path:'/hq/claims',query:{supplier:id}}"
      >本仓退供记录</RouterLink>
      <span class="grow"/>
      <button class="btn" @click="$emit('close')">关闭</button>
      <RouterLink
        v-if="vendor?.status==='active'" class="btn-primary" :to="{path:purchasingRoute(),query:{new:1,vendor:id}}"
      >新建采购单</RouterLink>
    </template>
  </Modal>
  <VendorEdit v-if="editing && vendor" :vendor="vendor" @saved="edited" @close="editing=false"/>
  <AgreementForm v-if="creating && vendor" :vendor="vendor" :initial="copied" @saved="saved" @close="creating=false"/>
  <Ask v-if="selected" title="撤回供货协议" :subtitle="selected.id" submit="确认撤回" danger :operation="remove" @close="selected=undefined">
    <p>撤回后，{{ selected.name }} 的后续询价将不再使用本条协议。</p>
  </Ask>
</template>

<style scoped>
.metrics { background: var(--light); border-radius: 8px }
.metrics dd { font-size: 20px }
</style>
