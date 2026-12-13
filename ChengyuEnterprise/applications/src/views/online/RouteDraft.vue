<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { type Note,type Route,type Driver,type Van,type Preview,objectives } from '@/core/delivery'
import { command } from '@/core/commerce'
import { useList } from '@/core/lists'
import { post } from '@/core/rpc'
import { qty,timeOf } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import RoutePreview from './RoutePreview.vue'

const props=defineProps<{store:string;notes:Note[]}>()
const emit=defineEmits<{saved:[r:Route];close:[]}>()
const options={store_id:props.store}
const drivers=useList<Driver>('delivery/drivers',options,{size:100})
const vans=useList<Van>('delivery/vans',options,{size:100})
const {perform,working,reason}=useAction()
const name=ref('')
const date=ref(props.notes[0].promised)
const driver=ref('')
const van=ref('')
const objective=ref('arrival')
const starts=ref('')
const pace=ref<number|string>('')
const keep=ref(false)
const route=shallowRef<Preview>()
const vehicle=computed(()=>vans.items.value.find(v=>v.id===van.value))
const request=computed(()=>({
  ...command(props.store),name:name.value||undefined,day:date.value,driver:driver.value,van:van.value,
  notes:props.notes.map(n=>n.id),starts:starts.value,mean_kph:pace.value||undefined,objective:objective.value,keep_order:keep.value,
}))
watch(request,()=>{route.value=undefined;reason.value=''})
watch(drivers.items,items=>{
  if (!driver.value&&items.length) driver.value=items.find(v=>v.status==='available')?.id||items[0].id
})
watch(driver,key=>{
  const person=drivers.items.value.find(v=>v.id===key)
  van.value=person?.vehicle||''
  starts.value=person?.start_at||''
})
function save() {
  perform(async()=>{
    if (!route.value) {
      const input=request.value
      const result=await post<Preview>('delivery/plan',input)
      if (input===request.value) route.value=result
      return
    }
    const result=await post<Route>('delivery/rounds',request.value)
    notify('已安排配送车班',result.manifest)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal size="lg" title="编排路线" :subtitle="'已选 '+notes.length+' 份配送单'" :submit="route?'生成车班':'计算路线'"
    :disabled="!!route?.conflicts.length" :error="reason||drivers.error.value||vans.error.value"
    :pending="working" @close="$emit('close')" @submit="save">
    <div class="stack">
      <div class="form-grid three">
        <label class="field">车班名称<input v-model.trim="name" placeholder="日期与车牌"></label>
        <label class="field">配送日<input type="date" v-model="date" required></label>
        <label class="field">驾驶员
          <select v-model="driver" required>
            <option value="">选择驾驶员</option>
            <option v-for="d in drivers.items.value" :key="d.id" :value="d.id">{{ d.name }} · {{ d.start_at }}–{{ d.end_at }}</option>
          </select>
        </label>
        <label class="field">车辆
          <select v-model="van" required>
            <option value="">选择车辆</option>
            <option v-for="v in vans.items.value" :key="v.id" :value="v.id">{{ v.plate }} · {{ v.kind }}</option>
          </select>
        </label>
        <label class="field">发车时间<input type="time" v-model="starts" required></label>
        <label class="field">平均时速（km/h）<input type="number" min="1" step="any" v-model="pace" placeholder="按站点标准"></label>
      </div>
      <div class="row-wide wrap">
        <select aria-label="规划目标" v-model="objective">
          <option v-for="(label,key) in objectives" :key :value="key">{{ label }}</option>
        </select>
        <label class="row-tight"><input type="checkbox" v-model="keep">沿用选单顺序</label>
      </div>
      <p class="gloss" v-if="vehicle">
        核定载重 {{ qty(vehicle.capacity_grams) }} kg　·　冷藏 {{ qty(vehicle.cold_grams) }} kg　·　冷冻 {{ qty(vehicle.frozen_grams) }} kg　·　{{ vehicle.boxes }} 箱
      </p>
      <template v-if="route">
        <RoutePreview :data="route" :stops="route.stops"/>
        <p v-for="(warning,i) in route.conflicts" :key="i" class="warning">{{ warning.note }}　{{ warning.label||warning.field }}</p>
        <p v-if="route.overtime" class="warning">预计超出当班时间 {{ route.overtime }} 分钟</p>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>站序</th><th>收货人 / 地址</th><th>到达 / 离开</th><th class="num">路程（km）</th><th class="num">装车顺序</th></tr></thead>
            <tbody><tr v-for="o in route.stops" :key="o.position">
              <td>{{ o.position }}</td><td>{{ o.customer }}<span class="aux">{{ o.address }}</span></td>
              <td>{{ timeOf(o.planned_in) }}–{{ timeOf(o.planned_out) }}</td>
              <td class="num">{{ qty(o.leg_meters) }}</td><td class="num">{{ o.load_order }}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
      <div v-else class="stack-tight">
        <div class="row-between wrap" v-for="o in notes" :key="o.id">
          <strong>{{ o.recipient }} · {{ o.address }}</strong>
          <span>{{ o.promised }}　{{ o.opens }}–{{ o.shuts }}</span>
        </div>
      </div>
    </div>
  </Modal>
</template>
