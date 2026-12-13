<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { BookOpenCheck } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { type Application, type Remittance } from '@/core/aftercare'
import { steps, type Inspection } from '@/core/parcel'
import { payments } from '@/core/labels'
import { shopId, operator, shift, online } from '@/core/station'
import { money, stamp } from '@/core/format'
import { useAction } from '@/core/notices'
import { useList } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{form:Application}>()
const emit=defineEmits<{paid:[item:Remittance];close:[]}>()
const records=useList<Inspection>('agency/inspections',current(()=>({document:props.form.id})))
const invoice=ref('')
const selected=ref('')
const defer=ref(false)
const {perform,working,reason}=useAction()
const batches=computed(()=>records.items.value.filter(r=>r.state==='sealed'))
watch(batches,list=>{
  selected.value=list.length===1?list[0].id:''
})
function pay() {
  perform(async()=>{
    const data=await issue<Remittance>('agency/requests/'+props.form.id+'/pay',{
      inspection:selected.value||undefined,invoice:invoice.value||undefined,defer:defer.value,
    })
    emit('paid',data)
  },true)
}
</script>

<template>
  <Modal title="确认柜台付款" :subtitle="form.id" submit="确认实付" :pending="working"
      :error="reason" :disabled="!shift||records.loading.value" @close="emit('close')" @submit="pay">
    <div class="stack">
      <p v-if="!shift" class="attention-line warn">受理店未开班，请先办理收银开班。</p>
      <div class="surface">
        <div class="desk-title">
          <h2>{{money(form.amount,form.currency,true)}}</h2>
          <span class="gloss">{{shortName(shopId)}} · {{operator}}</span>
        </div>
        <div class="body-line" v-for="p of form.payments" :key="p.position_no">
          <span>{{payments[p.method]||p.method}}　{{p.original}}</span>
          <strong>{{money(p.proposed,form.currency,true)}}</strong>
        </div>
      </div>
      <dl class="stub-list">
        <dt>原销售票</dt><dd>{{form.ticket}}</dd>
        <dt>服务工单</dt><dd>{{form.local_case}}</dd>
        <dt>收银班次</dt><dd>{{shift?.id||'—'}}</dd>
        <dt>回执有效至</dt><dd>{{stamp(form.expires_at)}}</dd>
      </dl>
      <AsyncState :loading="records.loading.value" :error="records.error.value" @retry="records.refresh">
        <label class="field">
          <span>凭据与实物</span>
          <select v-model="selected">
            <option value="">柜台直接收货，按回执办理</option>
            <option v-for="b in records.items.value" :value="b.id" :key="b.id" :disabled="b.state!=='sealed'">
              {{b.id}} · {{steps[b.state]?.[0]||b.state}} · {{b.pieces}} 项
            </option>
          </select>
        </label>
        <p v-if="records.total.value&&!selected" class="attention-line warn">仓内已有验退记录。如按该批次收货，请选已交班的验退单。</p>
      </AsyncState>
      <label class="field"><span>相关票据</span><input v-model.trim="invoice" placeholder="发票号，可留空"></label>
      <label class="row-tight" v-if="online"><input type="checkbox" v-model="defer">交班时一起递送付款联</label>
      <p v-else class="row-tight"><BookOpenCheck :size="16"/>当前离线，实付后留存本店，联网后递送。</p>
    </div>
  </Modal>
</template>
