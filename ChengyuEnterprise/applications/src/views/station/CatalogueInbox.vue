<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { Printer,Send } from 'lucide-vue-next'
import { currency,shop,shopId,today,stores,storeName,storeCurrency } from '@/core/station'
import { storeQuery,type PriceChange,type Product } from '@/core/catalog'
import { useList } from '@/core/lists'
import { type Announcement,type PriceMessage,copyOperation,choices,exchangeStates } from '@/core/exchange'
import { toMinor,fromMinor,money,amountStep,stamp } from '@/core/format'
import { useAction,notify } from '@/core/notices'
import { readPages,doc } from '@/core/rpc'
import { printSheets } from '@/core/paper'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import ProductLookup from '@/shared/ProductLookup.vue'
import DocRef from '@/shared/DocRef.vue'

const emit=defineEmits<{changed:[]}>()
const state=ref('')
const publishing=ref(false)
const issuing=ref(false)
const target=ref(shopId.value)
const unit=computed(()=>storeCurrency(target.value))
const date=ref(today.value)
const price=ref('')
const note=ref('')
const selected=shallowRef<Product>()
const sku=ref('')
const row=shallowRef<PriceMessage>()
const original=shallowRef<PriceChange>()
const choice=ref('head_office')
const counter=ref('')
const issued=useList<Announcement>('sync/announcements',()=>({...storeQuery(),sku:sku.value.trim()}),{enabled:publishing})
const inbox=useList<PriceMessage>('sync/inbox',()=>({...storeQuery(),sku:sku.value.trim(),state:state.value}),{enabled:()=>!publishing.value})
const {working,reason,perform}=useAction()

function create() {
  target.value=shopId.value
  price.value=''
  date.value=today.value
  selected.value=undefined
  note.value=''
  reason.value=''
  issuing.value=true
}
watch(unit,()=>{price.value=''})
function select(r:Product) {
  if(unit.value===currency.value) price.value=fromMinor(r.price,unit.value)
}
function send() {
  perform(async()=>{
    const message=await copyOperation<Announcement>('announce',{
      sku:selected.value!.sku,destination:target.value,price:toMinor(price.value,unit.value),
      effective:date.value,reason:note.value,
    })
    issuing.value=false
    if(target.value===shopId.value) {
      if(publishing.value) issued.refresh()
      publishing.value=true
    }
    notify('价格通知已发布',storeName(message.destination)+' · '+message.sku)
  },true)
}
async function originalChange(message:PriceMessage) {
  if(!message.conflicting) return
  for await(const part of readPages<PriceChange>('prices',{...storeQuery(),sku:message.sku})) {
    const chosen=part.items.find(r=>r.id===message.conflicting)
    if(chosen) return chosen
  }
}
function open(message:PriceMessage) {
  perform(async()=>{
    original.value=await originalChange(message)
    row.value=message
    choice.value='head_office'
    counter.value=fromMinor(message.new_price,currency.value)
  })
}
function decide() {
  perform(async()=>{
    const result=await copyOperation<PriceMessage>(doc('inbox',String(row.value!.message_id),'decide'),{
      decision:choice.value,price:choice.value==='custom'?toMinor(counter.value,currency.value):undefined,
    })
    row.value={...row.value!,...result}
    notify('价格裁决已登记',result.price_id)
    inbox.refresh()
    emit('changed')
  },true)
}
const execution=computed(()=>row.value?.decision==='local'?original.value?.price:row.value?.new_price)
function paper() {
  const entry=row.value!
  printSheets({
    title:'门店价格执行联',meta:[shop.value.name,'单号 '+entry.price_id,'生效日期 '+entry.effective],
    columns:['货号','下发价','原店价','采用方式','执行价（'+currency.value+'）'],
    rows:[[entry.sku,money(entry.new_price,currency.value),money(original.value?.price,currency.value),
      choices[entry.decision||'head_office'],money(execution.value,currency.value)]],
    after:['发布人　'+entry.source,'复核人　'+(entry.resolved_by||'__________'),'货架签收　______________'],
  })
}
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="!publishing" @click="publishing=false">门店收价</button>
      <button :aria-pressed="publishing" @click="publishing=true">总部通知</button>
    </div>
    <input type="search" v-model="sku" placeholder="商品货号">
    <select v-if="!publishing" v-model="state" aria-label="接收结果">
      <option value="">全部结果</option>
      <option v-for="s in ['conflict','applied','resolved']" :key="s" :value="s">{{ exchangeStates[s][0] }}</option>
    </select>
    <span class="grow"/>
    <button class="btn-primary" @click="create"><Send :size="16"/>发布价格</button>
  </div>
  <RecordSet v-if="!publishing" :source="inbox" v-slot="{items}" label="暂无已接收的价格" hint="联机后通过立即同步收取总部通知">
    <table class="grid-table">
      <thead><tr><th>序号</th><th>货号 / 版本</th><th>生效日</th><th class="num">下发价</th><th>发布人</th><th>接收时间</th><th>处理结果</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.message_id">
        <td>{{ r.message_id }}</td><td>{{ r.sku }}<span class="aux">第 {{ r.revision }} 版</span></td>
        <td>{{ r.effective }}</td><td class="num">{{ money(r.new_price,currency) }}</td>
        <td>{{ r.source }}</td><td class="timestamp">{{ stamp(r.accepted) }}</td>
        <td><StateTag :value="r.state" :terms="exchangeStates"/><span class="aux" v-if="r.decision">{{ choices[r.decision] }}</span></td>
        <td><button class="btn-link" @click="open(r)" :disabled="working">{{ r.state==='conflict'?'裁决':'执行联' }}</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else :source="issued" v-slot="{items}" label="尚无发往当前门店的通知">
    <table class="grid-table">
      <thead><tr><th>序号</th><th>货号</th><th>接收范围</th><th>生效日</th><th class="num">价格</th><th>发布人</th><th>发布时间</th><th>说明</th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.seq">
        <td>{{ r.seq }}</td><td>{{ r.sku }}</td><td>{{ r.destination==='*'?'所有门店':storeName(r.destination) }}</td>
        <td>{{ r.active_from }}</td><td class="num">{{ money(r.new_price,currency) }}</td>
        <td>{{ r.source }}</td><td class="timestamp">{{ stamp(r.announced_at) }}</td><td>{{ r.note }}</td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="issuing" title="发布价格" submit="确认发布" :pending="working" :error="reason" :disabled="!selected" @submit="send" @close="issuing=false">
    <div class="form-grid">
      <label class="field span-all">接收门店<select v-model="target" aria-label="接收门店">
        <option v-for="s in stores" :key="s.id" :value="s.id">{{ s.name }}　{{ s.currency }}</option>
      </select></label>
      <div class="field span-all">商品<ProductLookup v-model="selected" autofocus @select="select"/></div>
      <label class="field">下发价（{{ unit }}）<input type="number" :step="amountStep(unit)" :min="amountStep(unit)" v-model="price" required></label>
      <label class="field">生效日期<input type="date" v-model="date" required></label>
      <label class="field span-all">通知说明<textarea rows="2" v-model.trim="note" required/></label>
      <p class="subtle span-all">在目标门店执行同步后，按指定日期启用该价格。如有同日改价，需先处理冲突。</p>
    </div>
  </Modal>
  <Modal v-if="row" :title="row.state==='conflict'?'价格裁决':'门店价格执行联'" :subtitle="row.sku+'　·　'+row.effective+' 生效'"
    :submit="row.state==='conflict'?'确认裁决':undefined" :pending="working" :error="reason" @submit="decide" @close="row=undefined">
    <div class="stack-wide">
      <dl class="detail-grid">
        <div><dt>下发价</dt><dd>{{ money(row.new_price,currency,true) }}</dd></div>
        <div><dt>发布记录</dt><dd>{{ row.source }}　{{ stamp(row.announced_at) }}</dd></div>
        <div class="span-all"><dt>说明</dt><dd>{{ row.note||'—' }}</dd></div>
        <template v-if="original">
          <div><dt>同日门店调价</dt><dd>{{ money(original.price,currency,true) }}</dd></div>
          <div><dt>改价记录</dt><dd>{{ original.operator }}　{{ stamp(original.created_at) }}</dd></div>
          <div class="span-all"><dt>门店原因</dt><dd>{{ original.reason }}</dd></div>
        </template>
      </dl>
      <template v-if="row.state==='conflict'">
        <div class="row-wide wrap">
          <label v-for="(label,k) in choices" :key="k" class="field-inline"><input type="radio" :value="k" v-model="choice">{{ label }}</label>
        </div>
        <label v-if="choice==='custom'" class="field">新定价格（{{ currency }}）
          <input type="number" v-model="counter" :step="amountStep(currency)" :min="amountStep(currency)" required>
        </label>
      </template>
      <template v-else>
        <div class="row-between"><DocRef :code="row.price_id||''"/><span>{{ choices[row.decision||'head_office'] }}　{{ row.resolved_by }}</span></div>
        <div class="row-between">执行价<strong class="price-big">{{ money(execution,currency,true) }}</strong></div>
      </template>
    </div>
    <template #actions>
      <button class="btn" @click="row=undefined">关闭</button>
      <button class="btn-primary" @click="paper"><Printer :size="16"/>打印执行联</button>
    </template>
  </Modal>
</template>
