<script setup lang="ts">
import { computed, ref } from 'vue'
import { ChevronDown, ChevronUp, Split, X } from 'lucide-vue-next'
import { useAction, notify } from '@/core/notices'
import { operator, warehouseName } from '@/core/station'
import { doc, post } from '@/core/rpc'
import { qty, milli, money, quantityInput } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import type { Purchase, OrderLine } from './purchase'
import { valuation } from '../stock/stock'

interface Cargo {
  id:number
  line:OrderLine
  received:string
  rejected:string
  batch:string
  made:string
  expires:string
  bin:string
  inspection:boolean
  grade:string
  reason:string
  extra:boolean
}

const props=defineProps<{order:Purchase}>()
const emit=defineEmits<{saved:[order:Purchase];close:[]}>()
const {working,reason,perform} = useAction()
const carrier = ref('')
const waybill = ref('')
const reference = ref('')
let seq = 1
function cargo(line:OrderLine,partial=false):Cargo {
  return {
    id:seq++,line,received:partial?'0':quantityInput(line.outstanding_milli),rejected:'0',
    batch:'',made:'',expires:'',bin:'',inspection:false,grade:'A',reason:'',extra:partial,
  }
}
const rows = ref(props.order.lines.filter(l=>l.outstanding_milli).map(l=>cargo(l)))
const format = (r:Cargo)=>({
  sku:r.line.sku,position:r.line.position,qty_milli:milli(r.received),
  rejected_milli:milli(r.rejected),reason:r.reason||undefined,batch:r.batch||undefined,
  expires:r.expires||undefined,made:r.made||undefined,inspection:r.inspection,
  grade:r.grade,bin:r.bin||undefined,
})
const lines = computed(()=>rows.value.filter(r=>milli(r.received)||milli(r.rejected)).map(format))
const total = computed(()=>rows.value.reduce((sum,r)=>sum+valuation(accepted(r),r.line.cost),0))
const allInspect = computed({
  get:()=>rows.value.every(r=>r.inspection),
  set:(value:boolean)=>rows.value.forEach(r=>r.inspection=value),
})
function accepted(r:Cargo) {
  return milli(r.received)-milli(r.rejected)
}
function clear() {
  for (const row of rows.value) row.received=row.rejected='0'
}
function split(index:number) {
  const source=rows.value[index]
  const batch=cargo(source.line,true)
  batch.inspection=source.inspection
  const previous=rows.value.filter(x=>x.line.position===source.line.position)
    .reduce((sum,x)=>sum+accepted(x),0)
  batch.received=quantityInput(Math.max(0,source.line.outstanding_milli-previous))
  rows.value.splice(index+1,0,batch)
}
function save() {
  perform(async()=>{
    const received = new Map<number,number>()
    for (const r of rows.value) {
      const line = r.line
      if (accepted(r)<0) throw new Error(line.name+' 的拒收量大于到货量')
      const count = (received.get(line.position)||0)+accepted(r)
      if (count>line.outstanding_milli) throw new Error(line.name+' 本次累计实收超过剩余待收量')
      received.set(line.position,count)
    }
    const result=await post<Purchase>(doc('purchases',props.order.id,'receive'),{
      operator:operator.value,carrier:carrier.value,waybill:waybill.value,ref:reference.value,lines:lines.value,
    })
    notify('已登记收货',result.note_id)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal
    title="登记收货" :subtitle="order.id+' · '+order.supplier_name+' · '+warehouseName(order.warehouse_id)"
    size="xl" submit="确认入库" :pending="working" :disabled="!lines.length" :error="reason"
    @close="emit('close')" @submit="save"
  >
    <div class="stack-wide">
      <div class="form-grid three">
        <label class="field"><span>承运人</span><input v-model="carrier" placeholder="承运方或车牌"></label>
        <label class="field"><span>运单号</span><input v-model="waybill" placeholder="扫描运单"></label>
        <label class="field"><span>送货单号</span><input v-model="reference" placeholder="供应商送货单号"></label>
      </div>
      <div class="row-between wrap">
        <span class="gloss">未到货的行填零。实收量按到货扣除拒收计算。</span>
        <div class="actions">
          <label class="option"><input v-model="allInspect" type="checkbox">全单待检</label>
          <button type="button" class="btn-link" @click="clear">到货量清零</button>
        </div>
      </div>
      <div class="grid-wrap line">
        <table class="grid-table small">
          <thead>
            <tr><th>商品 / 单位</th><th class="num">待收</th><th>到货</th><th>拒收</th>
              <th>生产批号</th><th>到期日</th><th>待检</th><th>操作</th></tr>
          </thead>
          <tbody>
            <template v-for="(r,i) in rows" :key="r.id">
              <tr>
                <td>
                  <div class="main-item">{{ r.line.name }}</div>
                  <span class="aux">{{ r.line.sku }} · {{ r.line.unit }}</span>
                </td>
                <td class="num">{{ qty(r.line.outstanding_milli) }}</td>
                <td>
                  <input v-model="r.received" type="number" required min="0" class="qty-field"
                    :aria-label="r.line.sku+'到货量'" :step="r.line.weighted ? .001 : 1">
                </td>
                <td>
                  <input v-model="r.rejected" type="number" required min="0" class="qty-field"
                    :aria-label="r.line.sku+'拒收量'" :step="r.line.weighted ? .001 : 1">
                </td>
                <td><input v-model.trim="r.batch" class="text-field" placeholder="自动生成" :aria-label="r.line.sku+'批号'"></td>
                <td><input v-model="r.expires" type="date" :aria-label="r.line.sku+'到期日'" :min="r.made"></td>
                <td><input v-model="r.inspection" type="checkbox" :aria-label="r.line.sku+'待检'"></td>
                <td>
                  <div class="row-tight">
                    <button class="btn-icon small" type="button" title="另加一批" @click="split(i)"><Split :size="15"/></button>
                    <button class="btn-icon small" type="button" title="生产日、货位与等级" @click="r.extra=!r.extra">
                      <ChevronUp v-if="r.extra" :size="16"/><ChevronDown v-else :size="16"/>
                    </button>
                    <button
                      v-if="rows.some(x=>x.id!==r.id&&x.line.position===r.line.position)"
                      type="button" class="btn-icon small" title="删除本批" @click="rows.splice(i,1)"
                    ><X :size="15"/></button>
                  </div>
                </td>
              </tr>
              <tr v-if="r.extra || milli(r.rejected)>0" class="extra static">
                <td colspan="8">
                  <div class="row wrap">
                    <span>实收 {{ qty(accepted(r)) }} {{ r.line.unit }}</span>
                    <label v-if="milli(r.rejected)>0" class="field-inline">
                      拒收原因<input v-model.trim="r.reason" class="text-field" required placeholder="填写原因">
                    </label>
                    <template v-if="r.extra">
                      <label class="field-inline">生产日<input type="date" v-model="r.made" :max="r.expires"></label>
                      <label class="field-inline">货位<input v-model.trim="r.bin" class="text-field" placeholder="默认主货位"></label>
                      <label class="field-inline">
                        质量等级
                        <select v-model="r.grade"><option>A</option><option>B</option><option>C</option></select>
                      </label>
                    </template>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>
    <template #leading>
      <span class="subtle">{{ lines.length }} 个到货批次　实收成本</span>
      <strong class="price">{{ money(total,order.currency,true) }}</strong>
    </template>
  </Modal>
</template>

<style scoped>
.grid-table.small .qty-field { width: 86px }
.extra td { background: var(--light) }
.grid-table .text-field { width: 134px }
</style>
