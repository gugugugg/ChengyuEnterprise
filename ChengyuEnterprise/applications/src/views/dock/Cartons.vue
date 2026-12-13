<script setup lang="ts">
import { ref,reactive,watch } from 'vue'
import { ask,postDock,areas,type Carton,type Packing } from '@/core/receiving'
import { milli,quantityInput,stamp } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import PackingRow from './PackingRow.vue'

const props=defineProps<{sku:string}>()
const emit=defineEmits<{saved:[];close:[]}>()
const {working,perform,reason}=useAction()
const data=ref<Carton>()
const amount=ref('')
const quantity=ref('24')
const unit=reactive({length:1200,width:1000,height:1550})
const platform=reactive({board_height:140,board_weight:20000,gross_limit:850000,clearance:20})
const result=ref<Packing>()
const mode=ref('record')
const limits={length:'长',width:'宽',height:'限高'}
const extras={board_height:'板高 mm',board_weight:'空板重 g',gross_limit:'限重 g',clearance:'留边 mm'}
const dimensions={length:'箱长 mm',width:'箱宽 mm',height:'箱高 mm',gross:'毛重 g',max_stack:'可堆层数',above_max:'上压限重 g'}
const switches={upright:'正立',rotate:'允许转向',dedicated:'独占库位',pick_face:'优先拣选面'}
function load(){
  perform(async()=>{
    data.value=await ask<Carton>('cartons/'+props.sku)
    amount.value=quantityInput(data.value.per_case)
  },true)
}
function submit(){
  perform(async()=>{
    if(mode.value==='calculate'){
      result.value=await postDock<Packing>('pallets',{
        sku:props.sku,qty_milli:milli(quantity.value),platform:unit,...platform,
      })
    }else{
      data.value=await postDock<Carton>('cartons/'+props.sku,{...data.value,per_case:milli(amount.value)})
      notify('箱规已保存',data.value.name)
      result.value=undefined
      emit('saved')
    }
  },true)
}
watch([quantity,unit,platform],()=>{result.value=undefined})
load()
</script>

<template>
  <Modal :title="data?.name||'实物箱规'" :subtitle="sku+'　/　外箱包装与装托'" size="lg"
    :pending="working" :disabled="!data" :error="reason" :submit="mode==='record'?'保存箱规':'计算码放'"
    @close="emit('close')" @submit="submit">
    <div class="stack" v-if="data">
      <nav class="tabs">
        <button type="button" :aria-pressed="mode==='record'" @click="mode='record'">实物档案</button>
        <button type="button" :aria-pressed="mode==='calculate'" @click="mode='calculate'">装托试算</button>
      </nav>
      <template v-if="mode==='record'">
        <p class="subtle">{{data.updated?'最近登记　'+data.operator+'　'+stamp(data.updated):'现按商品档案和所属温层带出参考值。'}}</p>
        <div class="form-grid three">
          <label class="field"><span>包装类别</span><input v-model.trim="data.family" required></label>
          <label class="field"><span>每箱基本单位量</span><input type="number" v-model="amount" required step=".001"></label>
          <label class="field"><span>存储温层</span><select v-model="data.area">
            <option v-for="(name,k) in areas" :key="k" :value="k">{{name}}</option>
          </select></label>
          <label class="field" v-for="(name,k) in dimensions" :key="k"><span>{{name}}</span>
            <input type="number" v-model.number="data[k]" required>
          </label>
          <label class="field"><span>低温限值 ℃</span><input type="number" v-model.number="data.temp_low" required></label>
          <label class="field"><span>高温限值 ℃</span><input type="number" v-model.number="data.temp_high" required></label>
        </div>
        <div class="actions">
          <label class="row-tight" v-for="(name,k) in switches" :key="k">
            <input type="checkbox" v-model="data[k]" :true-value="1" :false-value="0">{{name}}
          </label>
        </div>
      </template>
      <template v-else>
        <p class="subtle">按已保存箱规计算。限高和限重均含空托盘。</p>
        <div class="form-grid three">
          <label class="field" v-for="(label,k) in limits" :key="k"><span>托盘{{label}} mm</span>
            <input v-model.number="unit[k]" type="number" required>
          </label>
          <label class="field" v-for="(label,k) in extras" :key="k"><span>{{label}}</span>
            <input v-model.number="platform[k]" type="number" required>
          </label>
          <label class="field"><span>拟到货量</span><input type="number" step=".001" v-model="quantity" required></label>
        </div>
        <PackingRow v-if="result" :row="result" :length="unit.length" :width="unit.width" :edge="platform.clearance"/>
      </template>
    </div>
  </Modal>
</template>
