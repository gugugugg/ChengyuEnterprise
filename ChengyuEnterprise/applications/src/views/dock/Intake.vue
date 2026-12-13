<script setup lang="ts">
import { ref,computed } from 'vue'
import { change,type Visit } from '@/core/receiving'
import { qty,quantityInput,milli } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{visit:Visit}>()
const emit=defineEmits<{saved:[accept:boolean];close:[]}>()
const {perform,working,reason}=useAction()
const at=ref('')
const rows=ref(props.visit.lines.map(r=>({
  line:r,actual:quantityInput(r.accepted_milli==null?r.quantity:r.accepted_milli+(r.rejected_milli||0)),
  refused:quantityInput(r.rejected_milli||0),temperature:r.temperature??'',grade:r.grade||'A',
  batch:r.batch||'',made:r.manufactured||'',end:r.expiry||'',reason:r.memo||'',inspection:!!r.inspection,
})))
const data=computed(()=>rows.value.map(r=>({
  sequence:r.line.sequence,qty_milli:milli(r.actual),rejected_milli:milli(r.refused),
  batch:r.batch||null,temperature:r.temperature===''?null:Number(r.temperature),
  reason:r.reason,manufactured:r.made||null,expiry:r.end||null,inspection:r.inspection?1:0,grade:r.grade,
})))
const accepted=computed(()=>data.value.reduce((sum,r)=>sum+r.qty_milli-r.rejected_milli,0))
const rejected=computed(()=>data.value.reduce((sum,r)=>sum+r.rejected_milli,0))
function save(hold=false){
  return perform(async()=>{
    const step=hold?'check':'accept'
    const r=await change(props.visit.id,step,{at:at.value,lines:data.value})
    if(hold)notify('已暂存验货明细',r.id)
    else notify('已验收入账',r.notes_issued?.join('、'))
    emit('saved',!hold)
  },true)
}
</script>

<template>
  <Modal size="xl" title="卸货验收" :subtitle="visit.id+'　'+visit.sender+'　'+visit.plate" submit="验收入账"
    :pending="working" :error="reason" @submit="save()" @close="emit('close')">
    <div class="stack">
      <p class="subtle">实卸含拒收部分，短交按实际到货量填报。入账后按采购单出具收货记录。</p>
      <div class="surface" v-for="(r,i) in rows" :key="r.line.sequence">
        <div class="paper-control">
          <b>{{r.line.sequence}}　{{r.line.name}}</b>
          <span class="stub-number">{{r.line.sku}}　{{r.line.purchase}}</span>
          <span class="grow"/>
          <span>预约 {{qty(r.line.quantity)}} {{r.line.unit}}</span>
          <span>净收 <b>{{qty(data[i].qty_milli-data[i].rejected_milli)}}</b> {{r.line.unit}}</span>
        </div>
        <div class="intake-fields">
          <label class="field"><span>实卸量</span><input type="number" :step="r.line.weighted ? .001:1" v-model="r.actual" required></label>
          <label class="field"><span>拒收量</span><input type="number" :step="r.line.weighted ? .001:1" v-model="r.refused"></label>
          <label class="field"><span>生产批号</span><input v-model.trim="r.batch" placeholder="包装标示"></label>
          <label class="field"><span>测温（℃）</span><input v-model="r.temperature" type="number" step="any"></label>
          <label class="field"><span>生产日</span><input type="date" v-model="r.made"></label>
          <label class="field"><span>到期日</span><input type="date" v-model="r.end"></label>
          <label class="field"><span>验收等级</span><select v-model="r.grade"><option>A</option><option>B</option><option>C</option></select></label>
          <label class="row-tight"><input type="checkbox" v-model="r.inspection">转质检待验</label>
          <label class="field span-all"><span>{{data[i].rejected_milli?'拒收原因':'验货备注'}}</span>
            <input v-model.trim="r.reason" :required="data[i].rejected_milli>0">
          </label>
        </div>
      </div>
      <div class="actions">
        <label class="field-inline">验收时刻<input type="time" v-model="at"></label>
        <span class="subtle">留空按当前时刻</span>
        <span class="grow"/>
        <span>预约 {{qty(visit.pieces)}}　拒收 {{qty(rejected)}}　实收 <b>{{qty(accepted)}}</b></span>
      </div>
    </div>
    <template #leading>
      <button type="button" class="btn" :disabled="working" @click="save(true)">暂存验货</button>
    </template>
  </Modal>
</template>

<style scoped>
.intake-fields { padding:var(--space); display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px }
@media(max-width:850px){ .intake-fields { grid-template-columns:1fr 1fr } }
</style>
