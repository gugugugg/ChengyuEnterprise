<script setup lang="ts">
import { reactive } from 'vue'
import { issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { operator } from '@/core/station'
import type { Fixture,Path } from '@/core/aisles'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{mode:string;fixtures:Fixture[];link?:Path}>()
const emit=defineEmits<{close:[];saved:[]}>()
const rack=props.fixtures.find(r=>r.code===props.mode)
const point=reactive({
  code:rack?.code||'',name:rack?.name||'',area:rack?.area||'',floor:rack?.floor||'1F',
  location:rack?.location||'',lead:rack?.lead||operator.value,width:rack?.width??1200,
  capacity:rack?.capacity??48,tiers:rack?.tiers??3,family:rack?.family||'',
})
const path=reactive({source:'IN',target:'',steps:5,one_way:0,active:1,...props.link})
const route=props.mode==='way'
const {working,perform,reason}=useAction()
function save(){
  perform(async()=>{
    if(route)await issue('floor/paths',path)
    else await issue('floor/fixtures',point)
    notify(route?'通道已更新':'货架已登记',route?path.source+' / '+path.target:point.code)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal :title="route?'通道设置':rack?'调整货架':'增设货架'" submit="保存" :pending="working" :error="reason"
    @close="emit('close')" @submit="save">
    <div class="form-grid" v-if="route">
      <label class="field"><span>起点货架</span><select v-model="path.source" required :disabled="!!link">
        <option v-for="r in fixtures" :value="r.code" :key="r.code">{{r.code}} {{r.name}}</option>
      </select></label>
      <label class="field"><span>终点货架</span><select v-model="path.target" required :disabled="!!link">
        <option v-for="r in fixtures" :key="r.code" :value="r.code">{{r.code}} {{r.name}}</option>
      </select></label>
      <label class="field"><span>实测步数</span><input type="number" min="1" required v-model="path.steps"></label>
      <label class="field"><span>允许通行</span><select v-model="path.one_way">
        <option :value="0">双向</option><option :value="1">单向</option>
      </select></label>
      <label class="row-tight"><input type="checkbox" :true-value="1" :false-value="0" v-model="path.active">通道开放</label>
    </div>
    <div class="form-grid" v-else>
      <label class="field"><span>货架号</span><input required v-model.trim="point.code" :readonly="!!rack"></label>
      <label class="field"><span>名称</span><input v-model.trim="point.name" required></label>
      <label class="field"><span>楼层</span><input required v-model.trim="point.floor"></label>
      <label class="field"><span>区域</span><input required v-model.trim="point.area"></label>
      <label class="field span-all"><span>位置说明</span><input required v-model.trim="point.location"></label>
      <label class="field"><span>品类</span><input v-model.trim="point.family"></label>
      <label class="field"><span>责任人</span><input required v-model.trim="point.lead"></label>
      <div class="form-grid three span-all">
        <label class="field"><span>架宽 · mm</span><input type="number" min="1" required v-model="point.width"></label>
        <label class="field"><span>层数</span><input type="number" min="1" required v-model="point.tiers"></label>
        <label class="field"><span>排面容量</span><input type="number" min="0" required v-model="point.capacity"></label>
      </div>
    </div>
  </Modal>
</template>
