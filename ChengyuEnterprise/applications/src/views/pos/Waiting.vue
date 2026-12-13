<script setup lang="ts">
import { computed,ref } from 'vue'
import { ArrowLeft,ChevronRight } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { useList } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { type Hold } from '@/core/trade'
import { profile,type Profile } from '@/core/club'
import { type ItemDetails,productAt,storeForm,storeQuery } from '@/core/catalog'
import { currency,shop } from '@/core/station'
import { money,qty,stamp } from '@/core/format'
import { type Basket } from './basket'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'

const props=defineProps<{basket:Basket}>()
const emit=defineEmits<{close:[];taken:[];hold:[]}>()
const {empty}=props.basket
const {items,error,loading,page,size,total,refresh}=useList<Hold>('holds',storeQuery,{size:10})
const {perform,reason,working}=useAction()
const selection=ref<{entry:Hold;who?:Profile;products:Map<string,ItemDetails>}>()
const selected=computed(()=>selection.value?.entry)
function view(entry:Hold) {
  perform(async()=>{
    const skus=[...new Set(entry.lines.map(r=>r.sku))]
    const products=await Promise.all(skus.map(r=>productAt(r)))
    const who=entry.member_id?await profile(entry.member_id):undefined
    selection.value={entry,who,products:new Map(products.map(p=>[p.sku,p]))}
  },true)
}
function take() {
  perform(async()=>{
    const {entry,products,who}=selection.value!
    const taken=await post<Hold>(doc('holds',entry.id,'take'),storeForm())
    props.basket.load(taken.lines.map(r=>({product:products.get(r.sku)!,quantity:r.qty_milli,source:'take'})),who,taken.coupon)
    notify('已取单',entry.name)
    emit('taken')
  },true)
}
</script>

<template>
  <Modal :title="selected?.name||'取回挂单'" :subtitle="selected?.id||shop.name"
    :pending="working" :error="reason" @close="emit('close')">
    <div class="stack">
      <p v-if="!empty" class="warning">当前销售单还有商品，请先挂单或完成收款。</p>
      <template v-if="selection&&selected">
        <div class="row-between"><span>{{ stamp(selected.created_at) }}</span><span>{{ selection.who?.name||'散客' }}　{{ selected.coupon }}</span></div>
        <div class="grid-wrap line"><table class="grid-table">
          <thead><tr><th>商品</th><th class="num">数量</th><th class="num">当前单价</th></tr></thead>
          <tbody><tr v-for="(r,i) in selected.lines" :key="i">
            <td>{{ selection.products.get(r.sku)?.name }}<span class="aux mono">{{ r.sku }}</span></td>
            <td class="num">{{ qty(r.qty_milli) }} {{ selection.products.get(r.sku)?.unit }}</td>
            <td class="num">{{ money(selection.products.get(r.sku)?.price,currency) }}</td>
          </tr></tbody>
        </table></div>
        <p class="subtle">取回后将按当前门店价格重新计价。</p>
      </template>
      <AsyncState v-else :error="error" :loading="loading" :empty="!items.length" label="没有等待取回的挂单" @retry="refresh">
        <div class="stack-tight">
          <button v-for="r in items" :key="r.id" :disabled="working" class="entry" @click="view(r)">
            <span class="grow"><strong>{{ r.name }}</strong>　{{ r.lines.length }} 行<small>{{ r.id }} · {{ r.member_id||'散客' }}</small></span>
            <span>{{ stamp(r.created_at) }}</span><ChevronRight :size="17"/>
          </button>
        </div>
        <Pager v-if="total>size" v-model="page" v-model:size="size" :total="total"/>
      </AsyncState>
    </div>
    <template v-if="selection||!empty" #actions>
      <button v-if="selection" class="btn-link" @click="selection=undefined;reason=''"><ArrowLeft :size="16"/>全部挂单</button>
      <span class="grow"/>
      <button v-if="!empty" class="btn" @click="emit('hold')">先挂当前单</button>
      <button v-else-if="selection" class="btn-primary" :disabled="working" @click="take">确认取单</button>
    </template>
  </Modal>
</template>

<style scoped>
.entry { display:flex; align-items:center; text-align:left; border:1px solid var(--line); gap:10px; padding:14px }
.entry:hover { background:var(--mist); border-color:var(--sea) }
.entry small { font-family:var(--font-ref); color:var(--quiet); display:block; margin-top:4px }
</style>
