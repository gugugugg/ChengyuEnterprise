<script setup lang="ts">
import { ref } from 'vue'
import { issue } from '@/core/district'
import { units, type Unit } from '@/core/mall'
import { separate } from '@/core/register'
import { useAction, notify } from '@/core/notices'
import { shop, today } from '@/core/station'
import Modal from '@/shared/Modal.vue'

const emit=defineEmits<{close:[];done:[unit:Unit]}>()
const code=ref('')
const name=ref('')
const floor=ref('')
const zone=ref('')
const kind=ref('shop')
const area=ref('')
const frontage=ref('')
const leader=ref('')
const facilities=ref('')
const date=ref(today.value)
const location=ref('')
const {reason,perform,working}=useAction()
function add(){
  perform(async()=>{
    const unit=await issue<Unit>('mall/units',{
      code:code.value,name:name.value,floor:floor.value,zone:zone.value,kind:kind.value,
      area:Math.round(Number(area.value)*100),frontage:frontage.value?Math.round(Number(frontage.value)*100):undefined,
      location:location.value,facilities:separate(facilities.value),start_date:date.value,line_leader:leader.value,
    })
    notify('已登记铺位',unit.code+' · '+unit.name)
    emit('done',unit)
  },true)
}
</script>

<template>
  <Modal title="新增铺位" :subtitle="shop.name" submit="登记铺位" :pending="working" :error="reason" @close="emit('close')" @submit="add">
    <div class="stack">
      <div class="form-grid">
        <label class="field"><span>铺位号</span><input v-model.trim="code" required></label>
        <label class="field"><span>铺位名称</span><input v-model.trim="name" required></label>
        <label class="field"><span>楼层</span><input v-model.trim="floor" required></label>
        <label class="field"><span>分区</span><input v-model.trim="zone" required></label>
        <label class="field"><span>类型</span><select v-model="kind">
          <option v-for="(title,k) in units" :key="k" :value="k">{{title}}</option>
        </select></label>
        <label class="field"><span>启用日</span><input v-model="date" type="date" required></label>
        <label class="field"><span>面积 ㎡</span><input type="number" step="0.01" v-model="area" min="0.01" required></label>
        <label class="field"><span>面宽 m</span><input type="number" step="0.01" v-model="frontage"></label>
        <label class="field"><span>位置</span><input v-model.trim="location"></label>
        <label class="field"><span>楼面负责人</span><input v-model.trim="leader"></label>
      </div>
      <label class="field"><span>设施</span><input v-model="facilities" placeholder="电表、照明、空调"></label>
    </div>
  </Modal>
</template>
