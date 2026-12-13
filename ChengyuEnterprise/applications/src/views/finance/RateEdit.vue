<script setup lang="ts">
import { ref } from 'vue'
import { type Rate,streams } from '@/core/forex'
import { regions } from '@/core/format'
import { storeForm } from '@/core/catalog'
import { post } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{initial?:Rate;date:string;purpose:string}>()
const emit=defineEmits<{saved:[r:Rate];close:[]}>()
const {working,perform,reason}=useAction()
const item=props.initial
const currency=ref(item?.currency||'USD')
const date=ref(item?.date||props.date)
const stream=ref(item?.stream||props.purpose)
const region=ref(item?.region||'*')
const rate=ref(item?.rate||'')
const bid=ref(item?.bid||'')
const ask=ref(item?.ask||'')
const source=ref(item?.source||'集团资金处')
const reference=ref(item?.source_ref||'')
const memo=ref('')
const draft=ref(false)
function save() {
  perform(async()=>{
    const result=await post<Rate>('fx/rates',{
      ...storeForm(),date:date.value,currency:currency.value,region:region.value,stream:stream.value,
      rate:String(rate.value),bid:bid.value?String(bid.value):undefined,ask:ask.value?String(ask.value):undefined,
      source:source.value,reference:reference.value,reason:memo.value,status:draft.value?'draft':'published',
    })
    notify(draft.value?'已保存牌价草稿':'牌价已发布',result.id)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal :title="item?'修订牌价':'登记牌价'" :subtitle="item?.id||'每 1 原币折合人民币元'" :submit="draft?'保存草稿':'登记并发布'"
    :pending="working" :error="reason" @submit="save" @close="$emit('close')">
    <div class="stack">
      <div class="form-grid">
        <label class="field">牌价日<input type="date" v-model="date" required></label>
        <label class="field">报价币种
          <select v-model="currency"><option value="USD">美元 USD</option><option value="JPY">日元 JPY</option></select>
        </label>
        <label class="field">适用地区
          <select v-model="region">
            <option value="*">通用</option><option v-for="(name,key) in regions" :key :value="key">{{ name }}</option>
          </select>
        </label>
        <label class="field">牌价用途
          <select v-model="stream"><option v-for="(name,key) in streams" :key :value="key">{{ name }}</option></select>
        </label>
      </div>
      <div class="form-grid three">
        <label class="field">中间价<input type="number" required v-model="rate" min="0.000001" step="0.000001" autofocus></label>
        <label class="field">买入价<input type="number" v-model="bid" min="0.000001" step="0.000001" placeholder="同中间价"></label>
        <label class="field">卖出价<input type="number" v-model="ask" min="0.000001" step="0.000001" placeholder="同中间价"></label>
      </div>
      <div class="form-grid">
        <label class="field">报价来源<input v-model.trim="source" required></label>
        <label class="field">来源单号<input v-model.trim="reference"></label>
        <label class="field span-all">说明<textarea v-model.trim="memo" rows="2"/></label>
      </div>
      <label class="row-tight"><input v-model="draft" type="checkbox">暂存为草稿，稍后发布</label>
    </div>
  </Modal>
</template>
