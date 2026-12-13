<script setup lang="ts">
import { ref } from 'vue'
import { current, issue } from '@/core/district'
import { type LeaseBook, type Tenant } from '@/core/mall'
import { currency, shop } from '@/core/station'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import SearchInput from '@/shared/SearchInput.vue'

const props=defineProps<{unit:string;first:string;last:string;space:number}>()
const emit=defineEmits<{close:[];created:[id:string]}>()
const start=ref(props.first)
const end=ref(props.last)
const area=ref(props.space/100)
const name=ref('')
const code=ref(props.unit)
const tenant=ref('')
const memo=ref('')
const jump=useJump()
const {working,reason,perform}=useAction()
const merchants=useList<Tenant>('mall/tenants',current(()=>({base_currency:currency.value})),{size:100})
function save(){
  perform(async()=>{
    const lease=await issue<LeaseBook>('mall/leases',{
      unit:props.unit,tenant:tenant.value,trade_name:name.value,starts:start.value,ends:end.value||undefined,
      external_code:code.value,space:Math.round(Number(area.value)*100),memo:memo.value,
    })
    notify('开柜申请已登记',lease.trade_name+' · '+lease.unit)
    emit('created',lease.id)
  },true)
}
</script>

<template>
  <Modal title="登记开柜" :subtitle="shop.name+' · '+unit" submit="登记申请" :pending="working"
    :error="reason||merchants.error.value" @submit="save" @close="emit('close')">
    <div class="stack">
      <div class="row-between wrap">
        <SearchInput v-model="merchants.search.value" @submit="merchants.find" placeholder="查询商户或联系人"/>
        <button type="button" class="btn-link" @click="jump.move('/hq/merchants')">去开商户</button>
      </div>
      <label class="field"><span>商户 · {{currency}}</span><select v-model="tenant" required>
        <option value="">请选择</option>
        <option v-for="t in merchants.items.value" :key="t.id" :value="t.id">{{t.id}}　{{t.name}}</option>
      </select></label>
      <div class="form-grid">
        <label class="field"><span>店招</span><input v-model.trim="name" placeholder="默认沿用商户简称"></label>
        <label class="field"><span>经营面积 ㎡</span><input v-model.number="area" type="number" step="0.01" required></label>
        <label class="field"><span>起租日</span><input v-model="start" type="date" required></label>
        <label class="field"><span>退租日</span><input v-model="end" type="date" :min="start"></label>
      </div>
      <label class="field"><span>收款机柜号</span><input v-model.trim="code" required></label>
      <label class="field"><span>招商备注</span><textarea v-model.trim="memo" rows="2"></textarea></label>
    </div>
  </Modal>
</template>
