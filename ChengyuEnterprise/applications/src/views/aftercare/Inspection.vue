<script setup lang="ts">
import { computed, ref } from 'vue'
import { ClipboardCheck, PackagePlus, RefreshCw } from 'lucide-vue-next'
import { current, shortName } from '@/core/district'
import { steps, delivery, type Inspection, type InventoryNote, type Parcel } from '@/core/parcel'
import { dispositions } from '@/core/aftercare'
import { shopId, depot, depotId, today, chooseShop } from '@/core/station'
import { stamp, money, qty } from '@/core/format'
import { useAction } from '@/core/notices'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import StateTag from '@/shared/StateTag.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import RecordSet from '@/shared/RecordSet.vue'
import ReceiveParcel from './ReceiveParcel.vue'
import InspectFile from './InspectFile.vue'

const jump=useJump()
const {perform,working}=useAction()
const selected=ref(jump.read('id'))
const registering=ref(false)
const document=ref(jump.read('application'))
const origin=ref('')
const incoming=ref('')
const state=ref('')
const day=ref('')
const sku=ref(jump.read('sku'))
const lot=ref(jump.read('lot'))
const from=ref('')
const to=ref('')
const result=ref('')
const detail=ref(!!lot.value)
const branch=computed({
  get:()=>shopId.value,
  set:(id:string)=>{perform(()=>chooseShop(id))},
})
const link=computed(()=>({
  original:origin.value,document:document.value,incoming:incoming.value,state:state.value,sku:sku.value,
}))
const receipts=useList<Inspection>('agency/inspections',current(()=>({...link.value,date:day.value})),{enabled:()=>!detail.value})
const lines=useList<InventoryNote>('agency/receiving',current(()=>({
  ...link.value,lot:lot.value,from:from.value,to:to.value,result:result.value,
})),{enabled:detail})
const sums=computed(()=>(lines.data.value as {totals?:{
  state:string;result:string;entries:number;expected:number;actual:number
}[]})?.totals||[])
function reload() {
  return detail.value?lines.refresh():receipts.refresh()
}
function clear() {
  document.value=origin.value=incoming.value=state.value=day.value=sku.value=''
  lot.value=from.value=to.value=result.value=''
  jump.consume('id','application','sku','lot')
}
function received(item:Parcel) {
  registering.value=false
  detail.value=false
  clear()
  selected.value=item.id
  reload()
}
function close() {
  selected.value=''
  jump.consume('id')
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>退货验收</h1><p>{{depot.name}}　/　{{today}}　·　联合售后</p></div>
      <div class="actions">
        <label class="row-tight">受理店
          <ShopSelect v-model="branch" label="受理店" :warehouse="depotId" :disabled="working" />
        </label>
        <button class="btn" @click="reload"><RefreshCw :size="15"/>刷新</button>
        <button class="btn-primary" @click="registering=true"><PackagePlus :size="16"/>登记收件</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!detail" @click="detail=false">验退交班簿</button>
        <button :aria-pressed="detail" @click="detail=true">实收明细</button>
      </div>
      <div class="tools">
        <input placeholder="申请号" v-model.lazy.trim="document" aria-label="申请号">
        <input placeholder="包裹单号" v-model.lazy.trim="incoming" aria-label="包裹单号">
        <input placeholder="货号" v-model.lazy.trim="sku" aria-label="货号">
        <ShopSelect label="销售店" v-model="origin" empty="全部销售店"/>
        <select v-model="state" aria-label="验退状态">
          <option value="">全部状态</option>
          <option v-for="k in ['received','checking','sealed','paid','returned']" :value="k" :key="k">{{steps[k][0]}}</option>
        </select>
        <template v-if="detail">
          <input placeholder="实收批号" v-model.lazy.trim="lot">
          <select v-model="result" aria-label="商品去向">
            <option value="">全部去向</option>
            <option v-for="([name],k) in dispositions" :key="k" :value="k">{{name}}</option>
          </select>
          <input type="date" aria-label="收件首日" v-model="from">至<input type="date" aria-label="收件末日" v-model="to">
        </template>
        <input type="date" v-else aria-label="收件日" v-model="day">
        <button class="btn-link" @click="clear">清除条件</button>
      </div>
      <RecordSet v-if="!detail" :source="receipts" label="没有符合条件的收件记录" hint="按已核准的联办申请号登记收件。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr>
              <th>验退号 / 申请号</th><th>收件</th><th>销售门店</th><th>状态</th>
              <th class="num">品项</th><th class="num">应退款</th><th>经办</th><th>交班</th><th class="stick">验收</th>
            </tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.id">
                <td>
                  <button class="stub-number" @click="selected=r.id">{{r.id}}</button>
                  <span class="aux mono">{{r.document}}</span>
                </td>
                <td class="nowrap">{{delivery[r.handling]||r.handling}}<span class="aux">{{r.incoming||stamp(r.receive_at)}}</span></td>
                <td class="nowrap">{{shortName(r.original)}}<span class="aux mono">{{r.ticket}}</span></td>
                <td><StateTag :value="r.state" :terms="steps"/></td>
                <td class="num">{{r.pieces}}</td><td class="num">{{money(r.amount,r.currency,true)}}</td>
                <td class="nowrap">{{r.clerk}}<span class="aux">柜面 · {{r.operator}}</span></td>
                <td class="nowrap">{{r.inspection||'—'}}<span v-if="r.closed_at" class="aux">{{stamp(r.closed_at)}}</span></td>
                <td class="stick">
                  <button class="btn btn-small" @click="selected=r.id">
                    <ClipboardCheck :size="15"/>{{['received','checking'].includes(r.state)?'验货':'查看'}}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
      <template v-else>
        <div v-if="sums.length" class="paper-control">
          <span class="row-tight" v-for="r in sums" :key="r.state+r.result">
            <StateTag :terms="steps" :value="r.state"/> {{dispositions[r.result]?.[0]||'未清点'}} {{r.entries}} 项
          </span>
        </div>
        <RecordSet :source="lines" label="没有符合条件的退货明细">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr>
                <th>商品</th><th>验退号</th><th>实收批号</th><th>外观</th><th>去向</th>
                <th class="num">应收</th><th class="num">实收</th><th>收发单</th><th>退款单</th>
              </tr></thead>
              <tbody>
                <tr v-for="r in items" :key="r.id+r.line">
                  <td class="nowrap">{{r.article}}<span class="aux mono">{{r.sku}}</span></td>
                  <td>
                    <button class="stub-number" @click="selected=r.id">{{r.id}}</button>
                    <span class="aux">{{stamp(r.receive_at)}}</span>
                  </td>
                  <td>{{r.lot||'—'}}<span class="aux" v-if="r.expires">至 {{r.expires}}</span></td>
                  <td>{{r.appearance||'—'}}<span class="aux">{{r.notes}}</span></td>
                  <td><StateTag v-if="r.result" :terms="dispositions" :value="r.result"/><span v-else>未验</span></td>
                  <td class="num">{{qty(r.qty_milli)}} {{r.unit}}</td>
                  <td class="num" :class="{warning:r.qty_milli!==r.received_milli}">{{qty(r.received_milli)}} {{r.unit}}</td>
                  <td class="mono">{{r.movement||'—'}}</td><td class="mono">{{r.refund_no||'—'}}</td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
    </section>
    <ReceiveParcel v-if="registering" :code="document" @close="registering=false" @received="received"/>
    <InspectFile v-if="selected" :code="selected" :key="selected" @close="close" @changed="reload"/>
  </section>
</template>

<style scoped>
.tools input:not([type=date]) { width: 165px }
</style>
