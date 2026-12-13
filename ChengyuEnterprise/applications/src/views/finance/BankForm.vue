<script setup lang="ts">
import { computed,nextTick,ref } from 'vue'
import { Download,Plus,Trash2 } from 'lucide-vue-next'
import { storeForm } from '@/core/catalog'
import { currency,shop } from '@/core/station'
import { useRows } from '@/core/slice'
import { amountStep,money,toMinor } from '@/core/format'
import { useAction,notify } from '@/core/notices'
import { type SettlementRecord,bankChannels,bankHeaders,emptyLine,parseTransfers } from '@/core/bank'
import { post } from '@/core/rpc'
import { saveSheet } from '@/core/export'
import Modal from '@/shared/Modal.vue'
import Pager from '@/shared/Pager.vue'

const props=defineProps<{method:string;start:string;end:string}>()
const emit=defineEmits<{close:[];saved:[id:string]}>()
const {perform,working,reason}=useAction()
const batch=ref('')
const source=ref(bankChannels[props.method]+'清算回单')
const start=ref(props.start)
const end=ref(props.end)
const draft=ref('')
const rows=ref([emptyLine(end.value)])
const editing=ref(false)
const file=ref<HTMLInputElement>()
const encoding=ref('utf-8')
const {page,size,count,portion,locate}=useRows(rows,10)
const entries=computed(()=>rows.value.map(r=>({
  reference:r.reference,order_id:r.order_id,amount:toMinor(r.amount,currency.value),
  fee:toMinor(r.fee,currency.value),settled_at:r.settled_at,
})))
const amount=computed(()=>entries.value.reduce((s,r)=>s+r.amount,0))
const fees=computed(()=>entries.value.reduce((s,r)=>s+r.fee,0))
function add() {
  rows.value.push(emptyLine(end.value))
  nextTick(()=>locate(rows.value.length-1))
}
function read() {
  perform(async()=>{
    const input=file.value?.files?.[0]
    if (!input) return
    draft.value=new TextDecoder(encoding.value).decode(await input.arrayBuffer())
    source.value=input.name
  },true)
}
function importTable() {
  perform(async()=>{
    rows.value=parseTransfers(draft.value,end.value,currency.value)
    page.value=1
    editing.value=false
  },true)
}
function save() {
  perform(async()=>{
    const invalid=rows.value.findIndex(row=>String(row.amount)===''||!row.reference&&!row.order_id)
    if (invalid!==-1) {
      locate(invalid)
      throw Error('第 '+(invalid+1)+' 行请填写交易金额和小票号或渠道流水号')
    }
    const r=await post<SettlementRecord>('finance/statements',{
      ...storeForm(),method:props.method,lines:entries.value,batch:batch.value,source:source.value,
      from:start.value,to:end.value,
    })
    notify('回单已装入',r.id)
    emit('saved',r.id)
  },true)
}
</script>

<template>
  <Modal title="装入渠道回单" :subtitle="shop.name+' · '+bankChannels[method]+' · '+currency" size="xl" submit="生成对账单"
    :error="reason" :pending="working" :disabled="!batch.trim()||!rows.length||editing" @close="emit('close')" @submit="save">
    <div class="stack-wide">
      <div class="form-grid">
        <label class="field"><span class="required">渠道批次号</span><input v-model.trim="batch" required autofocus></label>
        <label class="field">回单来源<input v-model.trim="source"></label>
        <label class="field">起始日期<input type="date" v-model="start" :max="end" required></label>
        <label class="field">截止日期<input type="date" v-model="end" :min="start" required></label>
      </div>
      <div class="tabs compact">
        <button type="button" :aria-pressed="!editing" @click="editing=false">明细清单</button>
        <button type="button" :aria-pressed="editing" @click="editing=true">从表格导入</button>
      </div>
      <template v-if="editing">
        <div class="row-wide wrap">
          <input ref="file" type="file" accept=".csv,.tsv,.txt" aria-label="渠道回单文件" @change="read">
          <select v-model="encoding" aria-label="文件编码" @change="read">
            <option value="utf-8">UTF-8</option><option value="gbk">简体中文 GBK</option>
          </select>
          <button class="btn-link push" type="button" @click="saveSheet('渠道回单模板',bankHeaders,[])"><Download :size="16"/>回单模板</button>
        </div>
        <label class="field">
          <span>文件内容或表格粘贴</span>
          <textarea v-model="draft" rows="6" :placeholder="bankHeaders.join('，')" class="mono"/>
          <small>支持逗号和制表符分隔。金额按主币单位录入，负数可使用负号或会计括号。清算日期格式为年-月-日。</small>
        </label>
        <div class="row-between wrap">
          <span class="gloss">解析后会替换当前未提交的明细清单。</span>
          <button class="btn" type="button" @click="importTable" :disabled="!draft.trim()">解析回单</button>
        </div>
      </template>
      <template v-else>
        <div class="row-between wrap">
          <p class="gloss">提供销售小票号或渠道流水号，优先匹配小票号。</p>
          <button type="button" class="btn" @click="add"><Plus :size="15"/>增加明细</button>
        </div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>渠道流水号</th><th>销售小票号</th><th class="num">交易金额</th>
              <th class="num">手续费</th><th>清算日期</th><th></th>
            </tr></thead>
            <tbody><tr v-for="(r,i) in portion" :key="i">
              <td><input class="text-field" aria-label="渠道流水号" v-model.trim="r.reference"></td>
              <td><input class="text-field" aria-label="销售小票号" v-model.trim="r.order_id"></td>
              <td class="num"><input class="qty-field" type="number" aria-label="交易金额" v-model="r.amount" :step="amountStep(currency)" required></td>
              <td class="num"><input class="qty-field" type="number" aria-label="手续费" v-model="r.fee" :step="amountStep(currency)" placeholder="0"></td>
              <td><input type="date" v-model="r.settled_at" aria-label="清算日期"></td>
              <td class="fit"><button class="btn-icon" aria-label="删除明细" type="button" @click="rows.splice(rows.indexOf(r),1)"><Trash2 :size="15"/></button></td>
            </tr></tbody>
          </table>
        </div>
        <Pager v-model="page" v-model:size="size" :total="count" compact/>
      </template>
    </div>
    <template #leading>
      <div v-if="!editing" class="row-wide wrap">
        <span>总额 {{ money(amount,currency,true) }}</span><span>手续费 {{ money(fees,currency,true) }}</span>
        <strong>净到账 {{ money(amount-fees,currency,true) }}</strong>
      </div>
    </template>
  </Modal>
</template>

<style scoped>
.grid-table .text-field { width:100%; min-width:160px }
.grid-table td { padding-inline:9px }
</style>
