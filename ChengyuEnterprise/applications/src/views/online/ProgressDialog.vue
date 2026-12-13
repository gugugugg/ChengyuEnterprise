<script setup lang="ts">
import { computed,ref } from 'vue'
import { doc,post } from '@/core/rpc'
import { type OrderInfo,type Slot,command,moves,slotText,timeText,nextStage } from '@/core/commerce'
import { paymentLine,prepare } from '@/core/tenders'
import { useList } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { money,qty } from '@/core/format'
import TenderRows from '@/shared/TenderRows.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{order:OrderInfo;action:string;parcel?:string}>()
const emit=defineEmits<{saved:[r?:OrderInfo];close:[]}>()
const o=props.order
const slots=useList<Slot>('online/windows',{store_id:o.store_id,available:true},{enabled:props.action==='reschedule',size:100})
const slot=ref('')
const point=ref(o.pickup?.point||o.location_code||'一楼服务台')
const shelf=ref(o.pickup?.shelf||'')
const tracking=ref('')
const carrier=ref('澄屿同城')
const collector=ref(o.recipient)
const proof=ref('')
const seal=ref('')
const name=ref(o.recipient)
const phone=ref(o.phone)
const address=ref(o.address||'')
const postcode=ref(o.postcode||'')
const district=ref(o.district||'')
const note=ref(o.note||'')
const reasonText=ref('')
const parts=ref([paymentLine('wallet',o.receivable,o.currency)])
const tender=computed(()=>prepare(parts.value,o.currency,o.receivable))
const {working,perform,reason}=useAction()
const titles:Record<string,string>={modify:'修改收货信息',reschedule:'改约配送',point:'移动自提货位',seal:'登记封签',cancel:'取消订单'}
const title=titles[props.action]||nextStage(o)?.name||moves[props.action]
const disabled=computed(()=>props.action==='pay'?tender.value.payable!==0:
  props.action==='reschedule'?(!slot.value||slot.value===o.slot_id):false)
function values() {
  switch (props.action) {
    case 'modify':return {
      recipient:name.value,phone:phone.value,address:address.value,postcode:postcode.value,
      district:district.value,note:note.value,reason:reasonText.value,
    }
    case 'reschedule':return {slot_id:slot.value}
    case 'point':return {point:point.value,shelf:shelf.value}
    case 'cancel':return {reason:reasonText.value}
    case 'pay':return {payments:tender.value.payments}
    case 'ship':return o.delivery==='pickup'?{point:point.value,shelf:shelf.value}:
      {carrier:carrier.value,tracking:tracking.value||undefined}
    case 'complete':return {collector:collector.value,proof:proof.value}
  }
}
function save() {
  perform(async()=>{
    if (props.action==='seal'&&props.parcel) {
      await post(doc('online/boxes',props.parcel,'seal'),{...command(o.store_id),seal:seal.value})
      notify('封签已登记',props.parcel)
      emit('saved')
      return
    }
    const result=await post<OrderInfo>(doc('web-orders',o.id,props.action),{...command(o.store_id),...values()})
    notify('已办理'+title,result.id)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal :title :subtitle="parcel||o.id" :submit="action==='cancel'?'确认取消订单':'确认办理'"
    :disabled :error="reason||slots.error.value" :danger="action==='cancel'" :pending="working" @close="$emit('close')" @submit="save">
    <div class="stack">
      <template v-if="action==='pay'">
        <div class="row-between notch">
          <span>待收金额 · {{ o.currency }}</span><strong class="price-big">{{ money(o.receivable,o.currency,true) }}</strong>
        </div>
        <TenderRows v-model="parts" :due="o.receivable" :unit="o.currency" :allow-balance="!!o.member_id"/>
      </template>
      <template v-if="action==='modify'">
        <div class="form-grid">
          <label class="field">联系人<input v-model.trim="name" required></label>
          <label class="field">联系电话<input type="tel" v-model.trim="phone" required></label>
          <template v-if="o.delivery==='delivery'">
            <label class="field span-all">详细地址<input v-model.trim="address" required></label>
            <label class="field">配送区<input v-model.trim="district"></label>
            <label class="field">邮政编码<input v-model.trim="postcode"></label>
          </template>
        </div>
        <label class="field">订单备注<textarea rows="2" v-model.trim="note"/></label>
        <label class="field">修改原因<input v-model.trim="reasonText" required></label>
      </template>
      <template v-if="action==='ship'||action==='point'">
        <div class="row-between notch">
          <span>{{ o.recipient }}　{{ o.phone }}</span><strong>{{ o.parcels.length }} 箱 · {{ qty(o.weight_grams) }} kg</strong>
        </div>
        <template v-if="o.delivery==='pickup'">
          <label class="field">自提点<input v-model.trim="point" required></label>
          <label class="field">自提货位<input v-model.trim="shelf" placeholder="例如 B-15"></label>
        </template>
        <template v-else>
          <p>{{ o.address }}</p>
          <label class="field">承运方<input v-model.trim="carrier" required></label>
          <label class="field">运单号<input v-model.trim="tracking" placeholder="留空自动生成"></label>
        </template>
      </template>
      <template v-if="action==='reschedule'">
        <p>原时段　{{ o.slot?timeText(o.slot):'未预约' }}</p>
        <label class="field">变更至
          <select v-model="slot" required>
            <option value="">请选择可预约时段</option>
            <option v-for="s in slots.items.value" :key="s.id" :value="s.id">{{ slotText(s) }}</option>
          </select>
        </label>
        <p v-if="!slots.loading.value&&!slots.total.value" class="gloss">当前无可约时段，请先在配送日历内登记。</p>
      </template>
      <template v-if="action==='complete'">
        <div class="notch">
          <strong>{{ o.recipient }}　{{ o.phone }}</strong><p>{{ o.pickup?.point||o.address }}　{{ o.pickup?.shelf }}</p>
          <p>{{ o.tracking }}　·　{{ o.parcels.length }} 箱</p>
        </div>
        <label class="field">签收人<input v-model.trim="collector" required></label>
        <label class="field">交付凭据<textarea rows="2" v-model.trim="proof"/></label>
        <p class="gloss">签收后按门店营业日开具销售小票。</p>
      </template>
      <template v-if="action==='cancel'">
        <p>取消后将释放库存预留。
          <template v-if="o.captured">已收款项 {{ money(o.refundable,o.currency,true) }} 按原渠道退回。</template>
        </p>
        <label class="field">取消原因<textarea rows="3" v-model.trim="reasonText" required/></label>
      </template>
      <label v-if="action==='seal'" class="field">封签号<input autofocus v-model.trim="seal" required></label>
    </div>
  </Modal>
</template>
