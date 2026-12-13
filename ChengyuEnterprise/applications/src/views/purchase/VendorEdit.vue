<script setup lang="ts">
import { ref, reactive } from 'vue'
import { doc, post } from '@/core/rpc'
import { type Currency, fromMinor, toMinor, amountStep, units } from '@/core/format'
import { depotCurrency } from '@/core/station'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import { type Vendor, type VendorProfile } from './purchase'

const props=defineProps<{vendor?:Vendor}>()
const emit=defineEmits<{saved:[record:VendorProfile];close:[]}>()
const {working,reason,perform}=useAction()
const initial=props.vendor
const currency=ref<Currency>(initial?.currency||depotCurrency.value)
const enabled=ref(!initial || initial.status==='active')
const minimum=ref(fromMinor(initial?.minimum_order||0,currency.value))
const freight=ref(fromMinor(initial?.freight_threshold||0,currency.value))
const form=reactive({
  id:initial?.id||'',
  name:initial?.name||'',
  region:initial?.region||'',
  address:initial?.address||'',
  contact:initial?.contact||'',
  phone:initial?.phone||'',
  tax_no:initial?.tax_no||'',
  grade:initial?.grade||'B',
  terms:initial?.terms??30,
  lead_days:initial?.lead_days??3,
})
function submit() {
  perform(async()=>{
    const path=initial ? doc('suppliers',initial.id,'edit') : 'suppliers'
    const record=await post<VendorProfile>(path,{
      ...form,currency:currency.value,
      minimum_order:toMinor(minimum.value,currency.value),
      freight_threshold:toMinor(freight.value,currency.value),
      status:enabled.value?'active':'paused',
    })
    notify(initial?'已更新供货资料':'供应商已登记',record.name)
    emit('saved',record)
  },true)
}
</script>

<template>
  <Modal
    size="lg" :title="initial?'编辑供应商':'新增供应商'" :subtitle="initial?.id"
    submit="保存档案" :pending="working" :error="reason"
    @submit="submit" @close="$emit('close')"
  >
    <div class="stack-wide">
      <div class="form-grid three">
        <label class="field span-2">
          <span class="required">供应商全称</span><input v-model.trim="form.name" required autofocus placeholder="供货合同中的企业名称">
        </label>
        <label class="field">
          <span>供应商编码</span><input v-model.trim="form.id" :disabled="!!initial" placeholder="不填则自动生成">
        </label>
        <label class="field"><span class="required">联系人</span><input v-model.trim="form.contact" required></label>
        <label class="field"><span class="required">联系电话</span><input v-model.trim="form.phone" type="tel" required></label>
        <label class="field"><span>纳税识别号</span><input v-model.trim="form.tax_no"></label>
        <label class="field"><span>所属区域</span><input v-model.trim="form.region"></label>
        <label class="field span-2"><span>联系地址</span><input v-model.trim="form.address"></label>
      </div>
      <hr>
      <h3>供货条件</h3>
      <div class="form-grid three">
        <label class="field">
          <span>等级</span>
          <select v-model="form.grade"><option v-for="item in ['A','B','C','D']" :key="item">{{ item }}</option></select>
        </label>
        <label class="field">
          <span>账期</span>
          <span class="unit-input"><input v-model="form.terms" type="number" min="0" step="1" required><span>天</span></span>
        </label>
        <label class="field">
          <span>交货时间</span>
          <span class="unit-input"><input v-model="form.lead_days" type="number" min="0" step="1" required><span>天</span></span>
        </label>
        <label class="field">
          <span>结算币种</span>
          <select v-model="currency" :disabled="!!initial">
            <option v-for="(name,id) in units" :value="id" :key="id">{{ name }} · {{ id }}</option>
          </select>
        </label>
        <label class="field">
          <span>起订金额</span><input v-model="minimum" type="number" min="0" :step="amountStep(currency)" required>
        </label>
        <label class="field">
          <span>免运费门槛</span><input v-model="freight" type="number" min="0" :step="amountStep(currency)" required>
        </label>
      </div>
      <label v-if="initial" class="switchline">
        允许向此供应商订货<input v-model="enabled" type="checkbox">
      </label>
    </div>
  </Modal>
</template>
