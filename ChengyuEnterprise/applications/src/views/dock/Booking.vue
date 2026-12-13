<script setup lang="ts">
import { computed,onMounted,ref } from 'vue'
import { Plus,X } from 'lucide-vue-next'
import { ask,areas,change,dockScope,postDock,stages,type Visit,type Card } from '@/core/receiving'
import { useList } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { depot } from '@/core/station'
import { qty,milli,quantityInput } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import type { OrderHeader,OrderLine,Outstanding } from '../purchase/purchase'

interface Manifest extends OrderHeader {
  lines:(OrderLine&{available_milli:number;booked_milli:number})[]
  visits:Card[]
}
interface Pickup {
  order:Manifest
  amounts:string[]
  batches:string[]
}
const props=defineProps<{day:string;purchase?:string;revise?:Visit}>()
const emit=defineEmits<{close:[];done:[r:Visit]}>()
const {working,perform,reason}=useAction()
const present=props.revise
const day=ref(present?.day||props.day)
const dateChanged=ref(false)
const area=ref(present?.area||'')
const carrier=ref(present?.carrier||'供方自送')
const trailer=ref(present?.trailer||6500)
const plate=ref(present?.plate||'')
const driver=ref(present?.driver||'')
const waybill=ref(present?.waybill||'')
const earliest=ref(present?.from||'08:00')
const latest=ref(present?.to||'17:00')
const duration=ref(present?.duration||30)
const lift=ref(!!present?.lift)
const urgency=ref(present?.urgency||1)
const notes=ref(present?.notes||'')
const reasonText=ref('')
const pickup=ref<Pickup[]>([])
const purchase=ref(props.purchase||'')
const lines=useList<Outstanding>('sourcing/outstanding',dockScope(),{size:100,enabled:!present})
const headers=computed(()=>Array.from(new Map(lines.items.value.map(r=>[r.id,r])).values()))
const orders=computed(()=>pickup.value.map(({order,amounts,batches})=>({
  id:order.id,lines:order.lines.map((l,i)=>({
    sku:l.sku,position:l.position,qty_milli:milli(amounts[i]),batch:batches[i]||undefined,
  })).filter(s=>s.qty_milli>0),
})).filter(o=>o.lines.length))
function add(){
  perform(async()=>{
    const order=await ask<Manifest>('purchases/'+purchase.value)
    if(!pickup.value.length&&!dateChanged.value)day.value=order.expected||day.value
    if(!pickup.value.some(r=>r.order.id===order.id))pickup.value.push({
      order,amounts:order.lines.map(l=>quantityInput(l.available_milli)),batches:order.lines.map(()=>''),
    })
    purchase.value=''
  },true)
}
function save(){
  perform(async()=>{
    const params={
      day:day.value,area:area.value||undefined,carrier:carrier.value,trailer:trailer.value,plate:plate.value,
      driver:driver.value,waybill:waybill.value,earliest:earliest.value,latest:latest.value,
      duration:duration.value,lift:lift.value,urgency:urgency.value,notes:notes.value,
    }
    const r=present?await change(present.id,'reschedule',{...params,reason:reasonText.value})
      :await postDock<Visit>('visits',{...params,purchases:orders.value})
    notify(present?'预约已变更':'预约已登记',r.id+' · '+r.day)
    emit('done',r)
  },true)
}
onMounted(()=>{if(purchase.value)add()})
</script>

<template>
  <Modal size="xl" :title="present?'更改到货预约':'新建到货预约'" :subtitle="depot.name+'　/　以整车为单位安排卸货'"
    :error="reason" :pending="working" :disabled="!present&&!orders.length" :submit="present?'改期重排':'登记预约'"
    @close="emit('close')" @submit="save">
    <div class="stack">
      <template v-if="!present">
        <div class="actions">
          <label class="field-inline">待收订单
            <input v-model.trim="purchase" list="pending-purchases" placeholder="选择或输入采购单号" @keydown.enter.prevent="add">
            <datalist id="pending-purchases">
              <option v-for="r in headers" :key="r.id" :value="r.id">{{r.supplier_name}} · {{r.expected}}</option>
            </datalist>
          </label>
          <button type="button" class="btn" :disabled="!purchase||working" @click="add"><Plus :size="15"/>带入装车单</button>
          <small class="subtle">同仓多单可合车，分车时只填本车提货量。</small>
        </div>
        <section class="surface" v-for="(p,i) in pickup" :key="p.order.id">
          <div class="paper-control">
            <b>{{p.order.supplier_name}}</b><span class="stub-number">{{p.order.id}}</span>
            <span>{{p.order.warehouse_id}}　交期 {{p.order.expected}}</span><span class="grow"/>
            <button type="button" class="btn-icon" :aria-label="'移出'+p.order.id" @click="pickup.splice(i,1)"><X :size="15"/></button>
          </div>
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr><th>商品</th><th class="num">待收</th><th class="num">已约</th><th class="num">未约</th>
              <th>本车提货量</th><th>供方批号</th></tr></thead>
            <tbody><tr v-for="(r,k) in p.order.lines" :key="r.position">
              <td>{{r.name}} · {{r.unit}}<p class="subtle">{{r.sku}}</p></td>
              <td class="num">{{qty(r.outstanding_milli)}}</td><td class="num">{{qty(r.booked_milli)}}</td>
              <td class="num">{{qty(r.available_milli)}}</td>
              <td><input type="number" style="width:8em" :step="r.weighted?0.001:1"
                :aria-label="r.name+'本车提货量'" v-model="p.amounts[k]"></td>
              <td><input style="width:10em" v-model.trim="p.batches[k]" :aria-label="r.name+'批号'" placeholder="可在卸车时补记"></td>
            </tr></tbody>
          </table></div>
          <div v-if="p.order.visits.length" class="paper-control">
            <span v-for="r in p.order.visits" :key="r.id">
              {{r.carrier}}　{{r.plate}}　{{r.day}} <StateTag :terms="stages" :value="r.stage"/>
            </span>
          </div>
        </section>
      </template>
      <div class="form-grid three">
        <label class="field"><span>到货日</span><input type="date" v-model="day" @change="dateChanged=true" required></label>
        <label class="field"><span>最早可卸</span><input type="time" v-model="earliest" required></label>
        <label class="field"><span>最晚开始</span><input type="time" v-model="latest" required></label>
        <label class="field"><span>承运方</span><input v-model.trim="carrier" required></label>
        <label class="field"><span>运单号</span><input v-model.trim="waybill"></label>
        <label class="field"><span>司机</span><input v-model.trim="driver"></label>
        <label class="field"><span>车牌号</span><input v-model.trim="plate"></label>
        <label class="field"><span>车长（毫米）</span><input v-model.number="trailer" type="number" required></label>
        <label class="field"><span>卸货用时（分钟）</span><input v-model.number="duration" type="number" required></label>
        <label class="field"><span>温层</span><select v-model="area">
          <option value="">沿用首行货品温层</option>
          <option v-for="(name,k) in areas" :key="k" :value="k">{{name}}</option>
        </select></label>
        <label class="field"><span>优先级</span><select v-model="urgency">
          <option :value="1">常规</option><option :value="2">优先</option><option :value="3">急件</option>
        </select></label>
        <label class="row-tight"><input v-model="lift" type="checkbox">需要升降台</label>
        <label class="field span-all"><span>到货备注</span><input v-model.trim="notes"></label>
        <label v-if="present" class="field span-all"><span>更改原因</span><input v-model.trim="reasonText" required></label>
      </div>
    </div>
  </Modal>
</template>
