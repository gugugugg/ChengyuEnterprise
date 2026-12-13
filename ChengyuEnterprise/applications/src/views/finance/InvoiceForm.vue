<script setup lang="ts">
import { computed,onMounted,ref } from 'vue'
import { Plus,Trash2 } from 'lucide-vue-next'
import { doc,get,post } from '@/core/rpc'
import { storeForm,storeQuery } from '@/core/catalog'
import { useAction,notify } from '@/core/notices'
import { type Invoiceable,type InvoiceDetail } from '@/core/invoices'
import { currency,shop } from '@/core/station'
import { money,qty,percent } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{ticket?:string}>()
const emit=defineEmits<{close:[];saved:[id:string]}>()
const rows=ref<Invoiceable[]>([])
const kind=ref('personal')
const title=ref('')
const tax=ref('')
const recipient=ref('')
const code=ref(props.ticket||'')
const {working,perform,reason}=useAction()
const total=computed(()=>rows.value.reduce((n,r)=>n+r.total,0))
const included=computed(()=>rows.value.reduce((n,r)=>n+r.tax,0))
function add() {
  const key=code.value.trim()
  if (!key) return
  perform(async()=>{
    if (rows.value.some(r=>r.order_id===key)) throw Error('该小票已加入本单')
    const r=await get<Invoiceable>(doc('orders',key,'invoiceable'),storeQuery())
    if (r.currency!==currency.value) throw Error('销售币种与开票门店不一致')
    if (!r.lines.length) throw Error('该小票没有剩余可开票金额')
    rows.value.push(r)
    code.value=''
  },true)
}
function save() {
  perform(async()=>{
    const r=await post<InvoiceDetail>('finance/invoices',{
      ...storeForm(),title:title.value,tax_no:kind.value==='business'?tax.value:undefined,
      kind:kind.value,recipient:recipient.value||undefined,orders:rows.value.map(r=>r.order_id),
    })
    notify('发票已开具',r.id)
    emit('saved',r.id)
  },true)
}
onMounted(add)
</script>

<template>
  <Modal title="小票开票" :subtitle="shop.name+' · '+currency" size="lg" submit="确认开具"
    :disabled="!rows.length||!!code.trim()||!title.trim()" :pending="working" :error="reason" @close="emit('close')" @submit="save">
    <div class="stack-wide">
      <div class="row-tight">
        <input class="grow" v-model.trim="code" placeholder="输入小票号，回车加入" @keydown.enter.prevent="add" autofocus>
        <button type="button" class="btn" :disabled="working||!code" @click="add"><Plus :size="15"/>加入小票</button>
      </div>
      <section v-for="(r,i) in rows" :key="r.order_id" class="stack-tight">
        <div class="row-between">
          <strong class="mono">{{ r.order_id }}</strong>
          <div class="row-tight">{{ money(r.total,r.currency,true) }}
            <button type="button" class="btn-icon" aria-label="移除小票" @click="rows.splice(i,1)"><Trash2 :size="16"/></button>
          </div>
        </div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>商品</th><th class="num">数量</th><th class="num">税率</th><th class="num">税额</th><th class="num">可开票额</th></tr></thead>
            <tbody><tr v-for="s in r.lines" :key="s.item_no">
              <td>{{ s.name }}</td><td class="num">{{ qty(s.qty_milli) }}</td><td class="num">{{ percent(s.tax_bp) }}</td>
              <td class="num">{{ money(s.tax,r.currency) }}</td><td class="num">{{ money(s.total,r.currency) }}</td>
            </tr></tbody>
          </table>
        </div>
      </section>
      <div class="notch row-between" v-if="rows.length">
        <span>{{ rows.length }} 张小票　税额 {{ money(included,currency) }}</span>
        <strong>价税合计　{{ money(total,currency,true) }}</strong>
      </div>
      <div class="option-group">
        <label class="option"><input v-model="kind" type="radio" value="personal">个人</label>
        <label class="option"><input v-model="kind" type="radio" value="business">企业</label>
      </div>
      <div class="form-grid">
        <label class="field"><span class="required">发票抬头</span><input required v-model.trim="title"></label>
        <label class="field" v-if="kind==='business'"><span class="required">纳税识别号</span><input required v-model.trim="tax"></label>
        <label class="field">接收方<input v-model.trim="recipient" placeholder="手机号或邮箱"></label>
      </div>
    </div>
  </Modal>
</template>
