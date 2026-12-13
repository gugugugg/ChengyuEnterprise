<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CopyPlus, LoaderCircle, RotateCcw, Trash2 } from 'lucide-vue-next'
import { depot, today, operator } from '@/core/station'
import { useAction } from '@/core/notices'
import { get, post, doc } from '@/core/rpc'
import { amountStep, fromMinor, money, qty, shiftDays } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import StepQty from '@/shared/StepQty.vue'
import ProductPicker from '../stock/ProductPicker.vue'
import { findStock, type Stock } from '../stock/stock'
import { usePricing, type Cart, type CartLine } from './quote'
import { type Vendor, type Purchase, type Offer } from './purchase'
import VendorLookup from './VendorLookup.vue'

const props = defineProps<{vendor?:string;sku?:string;quantity?:number;expected?:string}>()
const emit = defineEmits<{close:[];created:[id:string]}>()
const cart = ref<Cart>({
  lines:[],expected:props.expected||'',freight:'0',discount:'0',reference:'',notes:'',
})
const {quote,currency,request,busy,warning} = usePricing(cart)
const {working,perform,reason} = useAction()
const pricingDate = ref(false)
const detail = ref(false)
const showDates = ref(false)
const total = computed(() => quote.value?.total)
const threshold = computed(() => {
  const supplier = cart.value.vendor
  const current = quote.value
  if (!supplier || !current) return ''
  if (current.subtotal<supplier.minimum_order) {
    return '距起订金额还差 '+money(supplier.minimum_order-current.subtotal,supplier.currency,true)
  }
  if (current.subtotal<supplier.freight_threshold) {
    return '距免运费还差 '+money(supplier.freight_threshold-current.subtotal,supplier.currency,true)
  }
  if (supplier.freight_threshold) return '已达免运费金额'
  return ''
})
let sequence = 1
watch(()=>cart.value.vendor,(supplier,last)=>{
  if (!supplier) return
  if (!pricingDate.value && !(props.expected && !last)) cart.value.expected = shiftDays(today.value,supplier.lead_days)
  if (last && last.currency!==supplier.currency) {
    cart.value.discount = cart.value.freight = '0'
    for (const r of cart.value.lines) r.custom=false
  }
})
function add(item:Stock, separate=false, amount=1000) {
  const same = cart.value.lines.find(r=>r.item.sku===item.sku)
  if (same && !separate) same.count += amount
  else cart.value.lines.push({key:sequence++,item,count:amount,custom:false,price:'',expected:''})
}
function custom(row:CartLine,index:number) {
  row.price = fromMinor(quote.value?.lines[index]?.cost ?? row.item.cost,currency.value)
  row.custom=true
}
function create() {
  perform(async()=>{
    const record = await post<Purchase>('purchases',request.value)
    emit('created',record.id)
  },true)
}
async function initial() {
  let vendor = props.vendor
  if (props.sku) {
    const stock = await findStock(props.sku)
    const n = props.quantity || stock.sale_pack*1000
    add(stock,false,n)
    if (!vendor) {
      const offers = await get<Offer[]>('sourcing/offers',{sku:stock.sku,qty_milli:n})
      vendor = offers.find(x=>x.currency===currency.value)?.supplier_id || offers[0]?.supplier_id
    }
  }
  if (vendor) cart.value.vendor = await get<Vendor>(doc('suppliers',vendor))
}
if (props.vendor || props.sku) perform(initial,true)
</script>

<template>
  <Modal
    size="xl" drawer title="新建采购单" :subtitle="depot.name+' · '+operator"
    submit="确认订货" :disabled="!quote || busy || !cart.vendor || !cart.lines.length"
    :error="reason || warning" :pending="working" @submit="create" @close="emit('close')"
  >
    <div class="stack-wide">
      <div class="form-grid three">
        <div class="field span-2">
          <span class="required">供应商</span>
          <VendorLookup v-model="cart.vendor" :disabled="working"/>
          <small v-if="cart.vendor">
            {{ cart.vendor.id }} · {{ currency }} · 账期 {{ cart.vendor.terms }} 天 · 常规交货 {{ cart.vendor.lead_days }} 天
          </small>
        </div>
        <label class="field">
          <span>预计到货</span>
          <input v-model="cart.expected" type="date" @change="pricingDate=true">
        </label>
      </div>
      <div class="tools compact">
        <ProductPicker repeated class="grow" @choose="add"/>
        <label class="option"><input v-model="showDates" type="checkbox">分行交期</label>
        <label class="option"><input v-model="detail" type="checkbox">显示参考成本</label>
      </div>
      <div class="empty-state" v-if="!cart.lines.length">
        <p>扫描条码或搜索商品开始订货</p>
        <small>选定供应商后，系统按订货量匹配协议价格。</small>
      </div>
      <div class="grid-wrap line" v-else>
        <table class="grid-table">
          <thead>
            <tr>
              <th>商品 / 规格</th><th>采购量</th>
              <th v-if="detail" class="num">在库成本</th>
              <th class="num">采购单价</th><th class="num">小计</th>
              <th v-if="showDates">交期</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row,i) in cart.lines" :key="row.key">
              <td>
                <div class="main-item">{{ row.item.name }}</div>
                <span class="aux">{{ row.item.sku }} · {{ row.item.size }} / {{ row.item.unit }}</span>
              </td>
              <td>
                <StepQty v-model="row.count" :weighted="!!row.item.weighted" :label="row.item.sku+'订货量'"/>
                <span class="aux">包装 {{ row.item.sale_pack }} · 可用 {{ qty(row.item.available_milli) }}</span>
              </td>
              <td class="num" v-if="detail">{{ money(row.item.cost,currency) }}</td>
              <td class="num">
                <div class="row-tight align-end" v-if="row.custom">
                  <input v-model="row.price" class="qty-field" type="number" min="0" :step="amountStep(currency)" required :aria-label="row.item.sku+'单价'">
                  <button type="button" class="btn-icon small" title="恢复自动取价" @click="row.custom=false"><RotateCcw :size="14"/></button>
                </div>
                <button v-else type="button" class="btn-link" :aria-label="'修改'+row.item.sku+'单价'" @click="custom(row,i)">
                  {{ money(quote?.lines[i]?.cost ?? row.item.cost,currency) }}
                </button>
                <span class="aux" :class="{accent:quote?.lines[i]?.agreement}">
                  {{ row.custom?'手工价':quote?.lines[i]?.agreement?'协议价':quote?'标准成本':'参考成本' }}
                </span>
              </td>
              <td class="num weight">{{ money(quote?.lines[i]?.total,currency) }}</td>
              <td v-if="showDates"><input v-model="row.expected" :aria-label="row.item.sku+'交期'" type="date"></td>
              <td>
                <div class="row-tight">
                  <button type="button" class="btn-icon" title="另起一行" @click="add(row.item,true)"><CopyPlus :size="16"/></button>
                  <button type="button" class="btn-icon" title="移除" @click="cart.lines.splice(i,1)"><Trash2 :size="16"/></button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="form-grid">
        <label class="field">
          <span>外部单号</span>
          <input v-model="cart.reference" placeholder="合同或供应商单号">
        </label>
        <label class="field">
          <span>备注</span>
          <input v-model="cart.notes" placeholder="交货地点、验收要求等">
        </label>
        <label class="field">
          <span>运费 · {{ currency }}</span>
          <input v-model="cart.freight" type="number" :step="amountStep(currency)" min="0" required>
        </label>
        <label class="field">
          <span>整单折让 · {{ currency }}</span>
          <input v-model="cart.discount" type="number" :step="amountStep(currency)" min="0" required>
        </label>
      </div>
      <div v-if="quote" class="row-between notch wrap">
        <span class="body-small">{{ threshold || '已完成询价' }}</span>
        <span>商品合计　<b>{{ money(quote.subtotal,currency,true) }}</b></span>
      </div>
    </div>
    <template #leading>
      <div class="row wrap">
        <span class="subtle">{{ cart.lines.length }} 行　订单金额</span>
        <LoaderCircle v-if="busy" :size="16" class="busy"/>
        <b v-else class="price-big">{{ money(total,currency,true) }}</b>
      </div>
    </template>
  </Modal>
</template>

<style scoped>
.grow { min-width: 255px }
.grid-wrap { max-height: 45vh }
.num .row-tight { justify-content: end }
td .aux { margin-top: 4px }
</style>
