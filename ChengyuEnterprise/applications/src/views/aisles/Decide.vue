<script setup lang="ts">
import { computed,ref } from 'vue'
import { current,issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { currency } from '@/core/station'
import { qty,money,percent,amountStep,fromMinor,toMinor,milli,quantityInput } from '@/core/format'
import { racks,type Floor } from '@/core/aisles'
import { actions,type Decision } from '@/core/merchandise'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{path:string;entry:Decision;editable:boolean}>()
const emit=defineEmits<{close:[];saved:[]}>()
const {data:item}=props.entry
const choice=ref(props.entry.choice)
const remarks=ref(props.entry.remarks||'')
const effective=ref(props.entry.start_date)
const face=ref(item.face??'')
const depth=ref(item.depth??'')
const destination=ref(item.destination||item.positions[0]||'')
const sale=ref(item.price!=null?fromMinor(item.price,currency.value):'')
const days=ref(item.safety_days||5)
const minimum=ref(item.minimum!=null?quantityInput(item.minimum):'')
const layout=computed(()=>['expand','introduce','reduce'].includes(choice.value))
const {data:floor}=useRead<Floor>('floor',current(()=>({date:effective.value})),layout)
const {working,perform,reason}=useAction()
function save(){
  perform(async()=>{
    const line={
      sku:item.sku,choice:choice.value,remarks:remarks.value,effective:effective.value,
      ...(layout.value?{destination:destination.value,face:face.value||undefined,depth:depth.value||undefined}:{}),
      ...(choice.value==='clear'&&sale.value!==''?{price:toMinor(sale.value,currency.value)}:{}),
      ...(choice.value==='replenish'?{safety_days:days.value,minimum:minimum.value===''?undefined:milli(minimum.value)}:{}),
    }
    await issue(props.path+'/decide',{lines:[line]})
    notify('意见已更新',item.name)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal :title="item.name" :subtitle="item.sku+' · '+item.category" :submit="editable?'登记意见':undefined"
    :pending="working" :error="reason" @close="emit('close')" @submit="save">
    <div class="stack">
      <dl class="stub-list">
        <dt>陈列位置</dt><dd>{{item.positions.join('、')||'—'}} · {{item.faces}} 面 {{item.locked?'固定':''}}</dd>
        <dt>成交单价 / 毛利率</dt><dd>{{money(item.unit_price,currency)}} / {{percent(item.margin_bp)}}</dd>
        <dt>可售量 / 日均销量</dt><dd>{{qty(item.available_milli)}} / {{qty(item.per_day)}} {{item.unit}}</dd>
        <dt>评估建议</dt><dd>{{item.choice_name}} · {{item.description}}</dd>
      </dl>
      <fieldset :disabled="!editable" class="form-grid">
        <label class="field"><span>办理意见</span><select v-model="choice">
          <option v-for="(name,k) in actions" :key="k" :value="k">{{name}}</option>
        </select></label>
        <label class="field"><span>生效日</span><input type="date" v-model="effective" required></label>
        <template v-if="layout">
          <label class="field span-all"><span>货架</span><select v-model="destination">
            <option value="">由楼面安排</option>
            <option v-for="r in racks(floor)" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}　余 {{r.remaining}} 面</option>
          </select></label>
          <label class="field"><span>调整后排面</span><input type="number" min="1" v-model="face" placeholder="按建议"></label>
          <label class="field"><span>进深</span><input type="number" min="1" v-model="depth" placeholder="沿用原陈列"></label>
        </template>
        <label v-else-if="choice==='clear'" class="field span-all">
          <span>清货价 · {{currency}}</span>
          <input type="number" :step="amountStep(currency)" v-model="sale" placeholder="留空转价格岗签收">
        </label>
        <template v-else-if="choice==='replenish'">
          <label class="field"><span>安全天数</span><input type="number" v-model="days" min="1"></label>
          <label class="field"><span>最低库存 · {{item.unit}}</span><input type="number" step=".001" v-model="minimum" placeholder="根据销量估算"></label>
        </template>
        <p v-else-if="choice==='remove'" class="attention-line warn span-all">本店自生效日起停止销售，并撤下原有陈列。</p>
        <label class="field span-all"><span>议定事项</span><textarea rows="3" v-model.trim="remarks"/></label>
      </fieldset>
    </div>
  </Modal>
</template>

<style scoped>
fieldset { border:0; padding:0; margin:0; min-width:0 }
</style>
