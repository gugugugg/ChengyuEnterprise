<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { Scale, ShoppingCart } from 'lucide-vue-next'
import { currency } from '@/core/station'
import { money,numeric,qty } from '@/core/format'
import { type Product } from '@/core/catalog'
import { scaleCodes,weigh,type Weight,type ScalePreset } from '@/core/equipment'
import { useAction } from '@/core/notices'
import { printSheets } from '@/core/paper'
import ProductLookup from '@/shared/ProductLookup.vue'
import Modal from '@/shared/Modal.vue'
import DevicePrint from '@/shared/DevicePrint.vue'

const props=defineProps<{product?:Product;preset?:ScalePreset;selling?:boolean}>()
const emit=defineEmits<{close:[];changed:[];add:[line:Weight];manual:[product:Product,quantity:number]}>()
const chosen=shallowRef(props.product)
const preset=computed(()=>props.preset||chosen.value)
const gross=ref<number|''>('')
const tare=ref<number|''>(props.preset?.tare_grams??'')
const manual=ref(false)
const net=ref<number|''>('')
const mode=ref(props.preset?.mode||'')
const result=shallowRef<Weight>()
const {perform,working,reason}=useAction()
function readWeight() {
  perform(async()=>{
    if(manual.value&&chosen.value) {
      emit('manual',chosen.value,Number(net.value))
      return
    }
    result.value=await weigh(preset.value!.sku,Number(gross.value),tare.value===''?undefined:Number(tare.value),mode.value)
    emit('changed')
  },true)
}
function reset() {
  gross.value=''
  result.value=undefined
}
function print() {
  const row=result.value!
  printSheets({
    title:row.name,compact:true,meta:[row.sku+'　'+row.created_at.slice(0,10)],
    receipt:[
      '净含量　'+qty(row.qty_milli)+' kg',
      '单价　'+money(row.price,currency.value,true)+' / kg',
      '总价　'+money(row.amount,currency.value,true),
      row.barcode,row.best_before?'保质至　'+row.best_before:'',
    ].join('\n'),
  })
}
</script>

<template>
  <Modal :title="result?'称重标签':'商品称重'" :subtitle="result?.id"
    :submit="result?undefined:manual?'加入本单':'确认称重'" :disabled="!preset||!(manual?net:gross)" :error="reason" :pending="working"
    @submit="readWeight" @close="emit('close')">
    <div class="stack" v-if="!result">
      <div v-if="!product&&!props.preset" class="field">称重商品<ProductLookup v-model="chosen" weighted autofocus/></div>
      <div v-if="preset" class="row-between">
        <div><h2>{{ preset.name }}</h2><span class="mono subtle">{{ preset.sku }}</span></div>
        <strong>{{ money(preset.price,currency,true) }} / {{ preset.unit }}</strong>
      </div>
      <div class="segments" v-if="selling">
        <button type="button" :aria-pressed="!manual" @click="manual=false">柜台秤</button>
        <button type="button" :aria-pressed="manual" @click="manual=true">录入净重</button>
      </div>
      <div class="form-grid">
        <label class="field" v-if="manual">净重（克）<input type="number" inputmode="numeric" min="1" step="1" v-model.number="net" required></label>
        <template v-else>
        <label class="field">毛重（克）
          <input type="number" inputmode="numeric" min="1" v-model.number="gross" required :autofocus="!!product||!!props.preset">
        </label>
        <label class="field">皮重（克）<input type="number" inputmode="numeric" min="0" v-model.number="tare" placeholder="使用秤上皮重"></label>
        <label class="field span-all">标签制式
          <select v-model="mode"><option value="">按秤上设置</option>
            <option v-for="(v,k) in scaleCodes" :key="k" :value="k">{{ v }}</option>
          </select>
        </label>
        </template>
      </div>
      <p class="subtle" v-if="!manual&&gross!==''&&tare!==''">扣皮后约 {{ numeric(gross-tare) }} 克，以称重回执为准</p>
    </div>
    <div v-else class="stack">
      <div class="row-between"><h2>{{ result.name }}</h2><span class="tag">{{ scaleCodes[result.mode] }}</span></div>
      <dl class="detail-grid three">
        <div><dt>毛重</dt><dd>{{ numeric(result.gross_grams) }} 克</dd></div>
        <div><dt>皮重</dt><dd>{{ numeric(result.tare_grams) }} 克</dd></div>
        <div><dt>净重</dt><dd class="weight">{{ qty(result.qty_milli) }} kg</dd></div>
        <div><dt>每公斤</dt><dd>{{ money(result.price,currency,true) }}</dd></div>
        <div><dt>保质至</dt><dd>{{ result.best_before||'—' }}</dd></div>
        <div><dt>小计</dt><dd class="price-big">{{ money(result.amount,currency,true) }}</dd></div>
      </dl>
      <p class="barcode mono">{{ result.barcode }}</p>
    </div>
    <template v-if="result" #actions>
      <button class="btn" @click="reset"><Scale :size="16"/>再称一份</button>
      <DevicePrint :id="result.id" template="scale" label="打印标签" @paper="print" @done="emit('changed')"/>
      <button v-if="selling" class="btn-primary" @click="emit('add',result!)"><ShoppingCart :size="16"/>加入本单</button>
      <button v-else class="btn-primary" @click="emit('close')">完成</button>
    </template>
  </Modal>
</template>

<style scoped>
.barcode { font-size:20px; letter-spacing:3px; padding:12px; background:var(--light); text-align:center }
</style>
