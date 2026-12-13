<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { Combine } from 'lucide-vue-next'
import { type Candidate,type Distribution,type Suggestion,type Wave,algorithms,transports,waveAction,warehouseSite } from '@/core/waves'
import { sections,timeText } from '@/core/commerce'
import { useList,useSelection } from '@/core/lists'
import { storeName,depot,today } from '@/core/station'
import { useAction,notify } from '@/core/notices'
import { qty,stamp,milli } from '@/core/format'
import { post } from '@/core/rpc'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'

const props=defineProps<{store:string}>()
const emit=defineEmits<{close:[];saved:[w:Wave]}>()
const {working,perform,reason}=useAction()
const delivery=ref('')
const name=ref(today.value+' 电商备货')
const mode=ref('fefo')
const size=ref(18)
const keep=ref(0)
const journey=ref(0)
const tote=ref(18)
const note=ref('')
const weight=ref(180)
const mixed=ref(false)
const planning=ref(false)
const {selection,selected,toggle,togglePage,clear}=useSelection<Candidate>()
const pack=shallowRef<Distribution>()
const proposal=shallowRef<Suggestion>()
const feed=useList<Candidate>('picking/available',()=>({...warehouseSite(props.store),delivery:delivery.value}),{size:10})
const totals=computed(()=>selected.value.reduce((a,b)=>a+b.weight_grams,0))
const ids=computed(()=>selected.value.map(s=>s.id))
const request=computed(()=>({
  ...waveAction(props.store),orders:ids.value,mode:mode.value,keep_days:keep.value,
  journey:journey.value,tote_grams:milli(tote.value),label:name.value,note:note.value,
}))
watch(request,()=>{pack.value=undefined;reason.value=''})
watch([mixed,size,weight,selection,delivery],()=>{proposal.value=undefined})
function suggest() {
  perform(async()=>{
    proposal.value=await post<Suggestion>('picking/suggest',{
      ...waveAction(props.store),orders:ids.value,max_orders:size.value,max_grams:milli(weight.value),mixed:mixed.value,
    })
  },true)
}
function group(list:string[]) {
  const available=selected.value
  clear()
  for (const row of available) if (list.includes(row.id)) toggle(row)
  planning.value=false
}
function save() {
  perform(async()=>{
    if (!pack.value) {
      const query=request.value
      const result=await post<Distribution>('picking/plan',query)
      if (request.value===query) pack.value=result
    } else {
      const result=await post<Wave>('picking/waves',request.value)
      notify('波次已编排',result.id)
      emit('saved',result)
    }
  },true)
}
</script>

<template>
  <Modal title="编排波次" size="xl" :subtitle="storeName(store)+' · '+depot.name" :pending="working" :error="reason"
    :submit="pack?'生成波次':'预览拣货路线'" :disabled="!selected.length||pack?.complete===false" @submit="save" @close="$emit('close')">
    <div class="stack">
      <div class="row-between wrap">
        <div class="row-tight">
          <select v-model="delivery" aria-label="选择方式">
            <option value="">全部方式</option><option value="pickup">自提</option><option value="delivery">配送</option>
          </select>
          <button type="button" class="btn-link" @click="clear">清空已选</button>
        </div>
        <div class="actions">
          <strong>已选 {{ selected.length }} 单 · {{ qty(totals) }} kg</strong>
          <button type="button" class="btn" @click="planning=!planning"><Combine :size="15"/>合批建议</button>
        </div>
      </div>
      <div class="surface">
        <RecordSet :source="feed" v-slot="{items}" label="没有可编排的已收款订单" compact>
          <table class="grid-table">
            <thead><tr>
              <th><input type="checkbox" aria-label="全选本页" :checked="items.every(o=>selection.has(o.id))" @change="togglePage(items)"></th>
              <th>订单 / 下单时间</th><th>收货人</th><th>履约 / 预约</th><th>温区</th><th class="num">行数</th><th class="num">重量（kg）</th>
            </tr></thead>
            <tbody><tr v-for="o in items" :key="o.id" class="clickable" @click="toggle(o)">
              <td><input type="checkbox" :aria-label="'选择'+o.id" :checked="selection.has(o.id)" @click.stop @change="toggle(o)"></td>
              <td><DocRef :code="o.id"/><span class="aux">{{ stamp(o.created_at) }}</span></td>
              <td>{{ o.recipient }}<span class="aux">{{ o.address }}</span></td>
              <td>{{ transports[o.delivery] }}<span class="aux" v-if="o.slot">{{ timeText(o.slot) }}</span></td>
              <td>{{ o.zones.map(z=>sections[z]).join('、') }}</td><td class="num">{{ o.detail_count }}</td><td class="num">{{ qty(o.weight_grams) }}</td>
            </tr></tbody>
          </table>
        </RecordSet>
      </div>
      <div v-if="planning" class="stack-tight">
        <div class="row-wide wrap">
          <label class="field-inline">每批最多订单<input type="number" v-model="size" min="1"></label>
          <label class="field-inline">最大重量（kg）<input type="number" v-model="weight" step="0.001" min="0.001"></label>
          <label class="row-tight"><input type="checkbox" v-model="mixed">混合履约</label>
          <button class="btn" type="button" :disabled="!selected.length||working" @click="suggest">计算建议</button>
        </div>
        <div class="row-between notch" v-for="(g,i) in proposal?.groups" :key="i">
          <span>第 {{ i+1 }} 批　{{ g.ids.length }} 单 · {{ g.lines }} 行 · {{ qty(g.grams) }} kg</span>
          <button type="button" class="btn-link" @click="group(g.ids)">仅选本批</button>
        </div>
        <p v-for="a in proposal?.rejected" :key="a.id" class="warning">{{ a.id }}　{{ a.reason }}</p>
      </div>
      <div class="form-grid three">
        <label class="field">波次名称<input v-model.trim="name" required></label>
        <label class="field">拣货原则
          <select v-model="mode"><option v-for="(label,key) in algorithms" :key :value="key">{{ label }}</option></select>
        </label>
        <label class="field">周转箱限重（kg）<input type="number" v-model="tote" min="0.001" step="0.001" required></label>
        <label class="field">预计在途天数<input type="number" min="0" v-model="journey" required></label>
        <label class="field">到货保留效期（天）<input type="number" min="0" v-model="keep" required></label>
        <label class="field">作业备注<input v-model.trim="note"></label>
      </div>
      <template v-if="pack">
        <div class="row-between wrap">
          <strong>{{ pack.stops.length }} 个拣货点　{{ pack.sections.length }} 个库区</strong>
          <span class="gloss">{{ pack.eligible }} 单可用货品齐备</span>
        </div>
        <p class="warning" v-if="pack.missing.length">请核对货位结余和效期　{{ pack.missing.map(item=>item.name).join('、') }}</p>
        <div v-if="pack.lines.length" class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>货位</th><th>商品</th><th>批次 / 效期</th><th>订单</th><th class="num">应拣</th></tr></thead>
            <tbody><tr v-for="(r,i) in pack.lines" :key="i">
              <td>{{ r.bin }}</td><td>{{ r.name }}</td><td>{{ r.batch }}　{{ r.expires }}</td><td>{{ r.order_id }}</td>
              <td class="num">{{ qty(r.quantity) }} {{ r.unit }}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
    </div>
  </Modal>
</template>

<style scoped>
.field-inline input { width:95px }
</style>
