<script setup lang="ts">
import { reactive,ref,shallowRef,watch } from 'vue'
import { type Tariff,type Plan,command } from '@/core/commerce'
import { type ColumnSpec } from '@/core/export'
import { amountStep,fromMinor,toMinor,milli,qty,percent,money } from '@/core/format'
import { storeCurrency,storeName,today } from '@/core/station'
import { doc,post } from '@/core/rpc'
import { useAction,notify } from '@/core/notices'
import { useList } from '@/core/lists'
import Download from '@/shared/Download.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'

const props=defineProps<{store:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const unit=storeCurrency(props.store)
const step=amountStep(unit)
const action=ref('')
const selected=shallowRef<Tariff>()
const table=useList<Tariff>('online/tariffs',{store_id:props.store},{size:10})
const {working,reason,perform}=useAction()
const charge=reactive({day:today.value,service:'standard',gross:'',weight:'',chilled:false,remote:false})
const answer=shallowRef<Plan['tariff']>()
const fields=reactive({
  service:'',name:'',start:today.value,end:'',included:'3',base:'',extra:'1',surcharge:'',
  cold:'',minimum:'',remote:'',freeCold:false,
})
const cols:ColumnSpec<Tariff>[]=[
  ['编号',r=>r.id],['服务',r=>r.name],['编码',r=>r.service],['币种',r=>r.currency],['首重克',r=>r.included_grams],
  ['基础运费',r=>fromMinor(r.base_amount,r.currency)],['续重克',r=>r.step_grams],['续费',r=>fromMinor(r.step_amount,r.currency)],
  ['温控费',r=>fromMinor(r.cold_amount,r.currency)],['免运门槛',r=>fromMinor(r.free_at,r.currency)],
  ['偏远加收',r=>percent(r.remote_bp)],['生效',r=>r.start_on],['失效',r=>r.end_on],
]
watch(charge,()=>{answer.value=undefined})
function quote() {
  perform(async()=>{
    answer.value=await post<Plan['tariff']>('online/shipping-quote',{
      ...command(props.store),service:charge.service,day:charge.day,gross:toMinor(charge.gross,unit),
      weight_grams:milli(charge.weight),chilled:charge.chilled,remote:charge.remote,
    })
  },true)
}
function start(item:Tariff) {
  charge.service=item.service
  reason.value=''
  action.value='quote'
}
function changed() {
  action.value=''
  emit('changed')
  table.refresh()
}
function save() {
  perform(async()=>{
    const cash=(value:string)=>toMinor(value,unit)
    const card=await post<Tariff>('online/tariffs',{
      ...command(props.store),name:fields.name,service:fields.service,start_on:fields.start,end_on:fields.end||undefined,
      base_amount:cash(fields.base),included_grams:milli(fields.included),step_grams:milli(fields.extra),
      step_amount:cash(fields.surcharge),cold_amount:cash(fields.cold),free_at:cash(fields.minimum),
      remote_bp:Math.round(Number(fields.remote)*100),chilled_free:fields.freeCold,
    })
    notify('运费标准已登记',card.id)
    changed()
  },true)
}
async function archive() {
  await post(doc('online/tariffs',selected.value!.id,'archive'),command(props.store))
  notify('运费标准已停用')
  changed()
}
</script>

<template>
  <Modal title="运费标准" size="xl" :subtitle="storeName(store)+' · '+unit" @close="$emit('close')">
    <RecordSet :source="table" compact v-slot="{items}" label="门店暂无运费标准">
      <table class="grid-table">
        <thead><tr>
          <th>服务</th><th>期间</th><th class="num">首重 / 续重</th><th class="num">温控</th>
          <th class="num">偏远加收</th><th class="num">免运门槛</th><th class="stick">操作</th>
        </tr></thead>
        <tbody><tr v-for="r in items" :key="r.id">
          <td><strong>{{ r.name }}</strong><span class="aux">{{ r.service }}</span></td>
          <td>{{ r.start_on }}<span class="aux">至 {{ r.end_on||'长期' }}</span></td>
          <td class="num">
            {{ money(r.base_amount,unit) }} / {{ qty(r.included_grams) }} kg
            <span class="aux">{{ money(r.step_amount,unit) }} / {{ qty(r.step_grams) }} kg</span>
          </td>
          <td class="num">{{ money(r.cold_amount,unit) }}</td><td class="num">{{ percent(r.remote_bp) }}</td>
          <td class="num">{{ r.free_at?money(r.free_at,unit):'—' }}<span class="aux" v-if="r.chilled_free">含温控</span></td>
          <td class="stick fit">
            <div class="row-buttons" v-if="r.state==='active'">
              <button class="btn-link" @click="start(r)">试算</button>
              <button class="btn-link" @click="selected=r;action='archive'">停用</button>
            </div>
            <span class="gloss" v-else>已停用</span>
          </td>
        </tr></tbody>
      </table>
    </RecordSet>
    <template #actions>
      <Download path="online/tariffs" :query="table.params.value" :columns="cols" :file="'运费标准_'+store"/>
      <span class="grow"/>
      <button class="btn-primary" @click="reason='';action='new'">新增标准</button>
    </template>
  </Modal>
  <Modal v-if="action==='new'" title="新增运费标准" :subtitle="storeName(store)+' · '+unit" submit="登记标准"
    :pending="working" :error="reason" @submit="save" @close="action=''">
    <div class="form-grid">
      <label class="field">服务名称<input v-model.trim="fields.name" required></label>
      <label class="field">服务编码<input v-model.trim="fields.service" required></label>
      <label class="field">生效日期<input type="date" v-model="fields.start" required></label>
      <label class="field">失效日期<input type="date" v-model="fields.end" :min="fields.start"></label>
      <label class="field">首重（kg）<input type="number" v-model="fields.included" min="0" step="0.001" required></label>
      <label class="field">基础运费<input type="number" v-model="fields.base" min="0" :step required></label>
      <label class="field">续重（kg）<input type="number" v-model="fields.extra" min="0.001" step="0.001" required></label>
      <label class="field">续重单价<input type="number" v-model="fields.surcharge" min="0" :step required></label>
      <label class="field">温控箱费<input type="number" v-model="fields.cold" min="0" :step></label>
      <label class="field">偏远加收（%）<input type="number" v-model="fields.remote" min="0" step="0.01"></label>
      <label class="field">免运门槛<input type="number" v-model="fields.minimum" min="0" :step></label>
      <label class="row-tight"><input type="checkbox" v-model="fields.freeCold">温控费参与减免</label>
    </div>
  </Modal>
  <Modal v-if="action==='quote'" title="运费试算" :subtitle="charge.service+' · '+unit" submit="试算运费"
    :pending="working" :error="reason" @submit="quote" @close="action=''">
    <div class="stack">
      <div class="form-grid">
        <label class="field">发运日期<input type="date" v-model="charge.day" required></label>
        <label class="field">商品金额<input type="number" v-model="charge.gross" min="0" :step required></label>
        <label class="field span-all">重量（kg）<input type="number" v-model="charge.weight" min="0" step="0.001" required></label>
        <label class="row-tight"><input v-model="charge.chilled" type="checkbox">含温控品</label>
        <label class="row-tight"><input v-model="charge.remote" type="checkbox">偏远地区</label>
      </div>
      <template v-if="answer">
        <div class="row-between" v-for="(p,i) in answer.parts" :key="i">
          <span>{{ p.title }} · {{ p.units }}</span><strong>{{ money(p.amount,unit) }}</strong>
        </div>
        <div class="notch row-between"><strong>运费合计</strong><span class="price">{{ money(answer.fee,unit,true) }}</span></div>
      </template>
    </div>
  </Modal>
  <Ask v-if="action==='archive'" title="停用运费标准" :subtitle="selected?.id" submit="确认停用" danger :operation="archive" @close="action=''">
    <p>{{ selected?.name }} 将于今天结束使用。</p>
  </Ask>
</template>
