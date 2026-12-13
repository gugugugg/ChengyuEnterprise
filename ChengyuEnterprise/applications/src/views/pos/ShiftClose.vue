<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Eraser } from 'lucide-vue-next'
import { type Shift,currency,refreshStatus,shift,shop } from '@/core/station'
import { denominations } from '@/core/shifts'
import { money,amountStep,toMinor,signedMoney } from '@/core/format'
import { storeForm } from '@/core/catalog'
import { post } from '@/core/rpc'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

type CountSheet=Record<number,number|''>
const emit=defineEmits<{close:[];saved:[row:Shift]}>()
const active=shift.value!
const notes=ref('')
const actual=ref('')
const saved='drawer.'+active.store_id+'.sheet'
const count=ref<CountSheet>(JSON.parse(sessionStorage.getItem(saved)||'{}'))
const rows=denominations[currency.value]
const using=ref(Object.keys(count.value).length>0)
const result=computed(()=>rows.reduce((n,d)=>n+Number(count.value[d]||0)*d,0))
const amount=computed(()=>using.value?result.value:toMinor(actual.value,currency.value))
const delta=computed(()=>amount.value-active.expected_cash)
const entered=computed(()=>using.value?rows.some(d=>count.value[d]!=null&&count.value[d]!==''):String(actual.value)!=='')
const {perform,working,reason}=useAction()
watch(count,data=>{
  if (Object.keys(data).length) sessionStorage.setItem(saved,JSON.stringify(data))
  else sessionStorage.removeItem(saved)
},{deep:true})
function save() {
  perform(async()=>{
    const result=await post<Shift>('shift/close',{...storeForm(),actual_cash:amount.value,note:notes.value})
    sessionStorage.removeItem(saved)
    await refreshStatus()
    notify('交班已完成',result.id)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal title="交班核对" :subtitle="shop.name+' · '+active.id" size="md" submit="确认交班"
    :pending="working" :error="reason" :disabled="!entered" @close="emit('close')" @submit="save">
    <div class="stack">
      <div class="row-between">
        <div><h3>{{ active.operator }}</h3><p class="gloss">钱箱应有 · {{ currency }}</p></div>
        <strong class="price-big">{{ money(active.expected_cash,currency,true) }}</strong>
      </div>
      <div class="tabs compact">
        <button type="button" :aria-pressed="!using" @click="using=false">直接录入</button>
        <button type="button" :aria-pressed="using" @click="using=true">按面额清点</button>
      </div>
      <template v-if="using">
        <div class="count">
          <label v-for="d in rows" :key="d">
            <span class="num">{{ money(d,currency,true) }}</span>
            <input type="number" min="0" placeholder="0" v-model.number="count[d]" :aria-label="money(d,currency)+'面额数量'">
          </label>
        </div>
        <div class="row-between">
          <button type="button" class="btn-link" @click="count={}"><Eraser :size="14"/>清空面额</button>
          <span>实点合计　<strong>{{ money(result,currency,true) }}</strong></span>
        </div>
      </template>
      <label class="field" v-else><span class="required">实点现金 · {{ currency }}</span>
        <input type="number" v-model="actual" min="0" :step="amountStep(currency)" placeholder="钱箱实际金额" required autofocus>
      </label>
      <div class="notch row-between" v-if="entered">
        <span>{{ !delta?'账实相符':delta>0?'长款':'短款' }}</span>
        <strong :class="{negative:!!delta}">{{ signedMoney(delta,currency) }}</strong>
      </div>
      <label class="field">交班备注<textarea rows="2" v-model="notes" placeholder="差异说明、未结事项等"/></label>
    </div>
  </Modal>
</template>

<style scoped>
.count { display:grid; grid-template-columns:1fr 1fr; gap:8px 26px }
.count label { display:grid; align-items:center; grid-template-columns:1fr 1fr; gap:12px }
.count input { width:100%; min-width:0; text-align:right }
@media(max-width:490px){
  .count { grid-template-columns:1fr }
}
</style>
