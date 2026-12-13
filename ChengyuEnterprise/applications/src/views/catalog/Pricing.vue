<script setup lang="ts">
import { ref } from 'vue'
import { Plus, Printer, RefreshCw, Tags } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { useList,useSelection } from '@/core/lists'
import { useJump } from '@/core/params'
import { currency,shop,today } from '@/core/station'
import { type PriceChange,type PriceLabel,storeQuery,storeForm } from '@/core/catalog'
import { stamp,money,signedMoney } from '@/core/format'
import { notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import Ask from '@/shared/Ask.vue'
import AddLabels from './AddLabels.vue'
import LabelPress from './LabelPress.vue'
import PriceForm from './PriceForm.vue'

const {read}=useJump()
const labels=ref(read('tab')==='labels')
const sku=ref(read('sku'))
const unprinted=ref(false)
const creating=ref(false)
const adding=ref(false)
const chosen=ref<PriceChange>()
const cancel=ref(false)
const preview=ref<PriceLabel[]>([])
const changes=useList<PriceChange>('prices',()=>({...storeQuery(),sku:sku.value}),{enabled:()=>!labels.value})
const queue=useList<PriceLabel>('labels',()=>({...storeQuery(),pending:unprinted.value||undefined}),{enabled:labels})
const {selection,selected,toggle,togglePage,clear}=useSelection<PriceLabel>()
function saved() {
  creating.value=false
  labels.value=false
  changes.refresh()
  notify('调价记录已刷新')
}
function finish() {
  adding.value=false
  labels.value=true
  preview.value=[]
  clear()
  queue.refresh()
}
async function withdraw() {
  await post(doc('prices',chosen.value!.id,'cancel'),storeForm())
  chosen.value=undefined
  changes.refresh()
  notify('已撤销调价')
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>调价与价签</h1><p>{{ shop.name }}　·　{{ currency }}</p></div>
      <div class="actions">
        <button class="btn" @click="adding=true"><Tags :size="16"/>制作价签</button>
        <button class="btn-primary" @click="creating=true"><Plus :size="17"/>新建调价单</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!labels" @click="labels=false">调价记录</button>
        <button :aria-pressed="labels" @click="labels=true">价签队列</button>
      </div>
      <template v-if="!labels">
        <div class="tools">
          <input v-model.trim="sku" placeholder="按完整货号筛选" aria-label="按完整货号筛选">
          <button class="btn-link" @click="sku=''">清除</button>
          <button class="btn-icon push" title="刷新" @click="changes.refresh"><RefreshCw :size="16"/></button>
        </div>
        <RecordSet :source="changes" v-slot="{items}" scroll label="暂无符合条件的调价单">
          <table class="grid-table">
            <thead><tr><th>单号 / 登记时间</th><th>商品</th><th class="num">原价</th><th class="num">新价</th>
              <th class="num">变动</th><th>生效日</th><th>经办人</th><th>状态</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.id" class="clickable" @click="chosen=r">
                <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
                <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }}</span></td>
                <td class="num">{{ money(r.old_price,currency) }}</td>
                <td class="num weight">{{ money(r.price,currency) }}</td>
                <td class="num" :class="r.price>r.old_price?'warning':'success'">{{ signedMoney(r.price-r.old_price,currency) }}</td>
                <td class="timestamp">{{ r.effective }}</td><td>{{ r.operator }}</td>
                <td>
                  <span v-if="r.state==='cancelled'" class="tag">已撤销</span>
                  <span v-else-if="r.effective>today" class="tag blue">待生效</span>
                  <span v-else class="tag green">已执行</span>
                </td>
                <td class="fit"><button class="btn-link">详情</button></td>
              </tr>
            </tbody>
          </table>
        </RecordSet>
      </template>
      <template v-else>
        <div class="tools">
          <label class="option"><input v-model="unprinted" type="checkbox">仅待打印</label>
          <button v-if="selected.length" class="btn-link" @click="clear">取消选择</button>
          <button class="btn push" :disabled="!selected.length" @click="preview=selected"><Printer :size="16"/>打印所选 {{ selected.length }}</button>
          <button class="btn-icon" title="刷新" @click="queue.refresh"><RefreshCw :size="16"/></button>
        </div>
        <RecordSet :source="queue" v-slot="{items}" scroll label="暂无待处理的价签">
          <table class="grid-table">
            <thead>
              <tr>
                <th class="fit"><input type="checkbox" :checked="items.every(r=>selection.has(r.id))" @change="togglePage(items)" aria-label="选择本页"></th>
                <th>价签号</th><th>商品</th><th class="num">标价</th><th>份数</th><th>打印时间</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in items" :key="r.id">
                <td><input type="checkbox" :checked="selection.has(r.id)" :aria-label="'选择'+r.id" @change="toggle(r)"></td>
                <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
                <td><div class="main-item">{{ r.description }}</div><span class="aux">{{ r.sku }} · {{ r.unit }}</span></td>
                <td class="num">{{ money(r.price,currency,true) }}</td>
                <td>{{ r.quantity }}</td><td class="timestamp">{{ r.printed_at?stamp(r.printed_at):'待打印' }}</td>
                <td class="fit"><button class="btn-link" @click="preview=[r]">预览</button></td>
              </tr>
            </tbody>
          </table>
        </RecordSet>
      </template>
    </section>
    <PriceForm v-if="creating" @saved="saved" @close="creating=false"/>
    <AddLabels v-if="adding" @saved="finish" @close="adding=false"/>
    <LabelPress v-if="preview.length" :records="preview" @saved="finish" @close="preview=[]"/>
    <Modal v-if="chosen" title="调价单" :subtitle="chosen.id" @close="chosen=undefined">
      <dl class="detail-grid">
        <div class="span-all"><dt>商品</dt><dd>{{ chosen.sku }} · {{ chosen.name }}</dd></div>
        <div><dt>调整前</dt><dd>{{ money(chosen.old_price,currency,true) }}</dd></div>
        <div><dt>调整后</dt><dd>{{ money(chosen.price,currency,true) }}</dd></div>
        <div><dt>生效日</dt><dd>{{ chosen.effective }}</dd></div>
        <div><dt>经办人</dt><dd>{{ chosen.operator }}</dd></div>
        <div class="span-all"><dt>调价原因</dt><dd>{{ chosen.reason }}</dd></div>
      </dl>
      <template #actions>
        <button v-if="chosen.state==='valid' && chosen.effective>=today" class="btn-link danger" @click="cancel=true">撤销调价</button>
        <span class="grow"/>
        <RouterLink class="btn" :to="{path:'/hq/products',query:{id:chosen.sku}}">商品档案</RouterLink>
        <button class="btn-primary" @click="chosen=undefined">完成</button>
      </template>
    </Modal>
    <Ask v-if="cancel" title="撤销本次调价" :subtitle="chosen?.id" submit="确认撤销" danger :operation="withdraw" @close="cancel=false">
      <p>商品将按其他有效调价或目录价销售。</p>
    </Ask>
  </main>
</template>
