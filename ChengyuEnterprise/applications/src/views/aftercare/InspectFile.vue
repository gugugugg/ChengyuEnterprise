<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowRight, CheckCheck, Save } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { delivery, operations, steps, type Parcel, type ParcelItem } from '@/core/parcel'
import { dispositions, type Disposition } from '@/core/aftercare'
import { stamp, milli, qty, quantityInput } from '@/core/format'
import { notify, useAction } from '@/core/notices'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import LogSteps from '@/shared/LogSteps.vue'

interface CheckItem {
  line:number
  amount:string|number
  kind:Disposition
  lot:string
  appearance:string
  made_on:string
  expires:string
  notes:string
}
const props=defineProps<{code:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const jump=useJump()
const {working,reason,perform}=useAction()
const base=computed(()=>'agency/inspections/'+props.code)
const {data:sheet,loading,error,refresh}=useRead<Parcel>(base,current())
const editing=computed(()=>sheet.value&&['received','checking'].includes(sheet.value.state))
const choice=ref<'seal'|'decline'>()
const opinion=ref('')
const rows=ref<CheckItem[]>([])
const events=computed(()=>[...(sheet.value?.history||[])].reverse().map(r=>({
  what:operations[r.topic]||steps[r.after_state]?.[0]||r.topic,who:r.clerk,when:r.occurred,note:r.comments,
})))
function row(item:ParcelItem):CheckItem {
  return {
    line:item.line,amount:quantityInput(item.received_milli??item.qty_milli),
    kind:item.result||'inspect',lot:item.lot||'',appearance:item.appearance||'',
    made_on:item.made_on||'',expires:item.expires||'',notes:item.notes||'',
  }
}
const changes=computed(()=>rows.value.filter((r,i)=>{
  if (!sheet.value) return false
  const before=sheet.value.items[i]
  return before.received_milli==null||JSON.stringify(row(before))!==JSON.stringify({...r,amount:String(r.amount)})
}))
const balanced=computed(()=>sheet.value?.totals.complete&&!changes.value.length)
watch(sheet,paper=>{
  rows.value=paper?.items.map(row)||[]
  opinion.value=''
})
function asListed() {
  sheet.value?.items.forEach((item,index)=>{
    rows.value[index].amount=quantityInput(item.qty_milli)
  })
}
function commit() {
  perform(async()=>{
    const lines=rows.value.map(r=>({
      line:r.line,received_milli:milli(r.amount),kind:r.kind,lot:r.lot,
      appearance:r.appearance,made_on:r.made_on||undefined,expires:r.expires||undefined,notes:r.notes,
    }))
    const record=await issue<Parcel>(base.value+'/receive',{lines,memo:opinion.value||undefined})
    sheet.value=record
    notify('实收记录已保存',record.totals.complete?'实物与回执相符，可交班':'实收数量与回执有差异')
    emit('changed')
  },true)
}
function conclude(memo:string) {
  perform(async()=>{
    const record=await issue<Parcel>(base.value+'/'+choice.value,{memo})
    sheet.value=record
    notify(choice.value==='seal'?'交班完成':'验退单已退回',record.id)
    emit('changed')
    choice.value=undefined
  },true)
}
</script>

<template>
  <Modal title="验退清点" :subtitle="code" size="xl" drawer :pending="working"
      :error="choice?'':reason" @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="sheet" class="stack">
        <header class="row-between wrap">
          <div class="row-tight">
            <StateTag :terms="steps" :value="sheet.state"/>
            <strong>{{shortName(sheet.original)}}</strong><ArrowRight :size="15"/><strong>{{shortName(sheet.outlet)}}</strong>
          </div>
          <span class="gloss">{{sheet.clerk}} 收到 · {{stamp(sheet.receive_at)}}</span>
        </header>
        <div class="split-fields">
          <dl class="slip-rows">
            <dt>联办申请</dt><dd>{{sheet.document}}</dd>
            <dt>原销小票</dt><dd>{{sheet.ticket}}</dd>
            <dt>退款号</dt><dd>{{sheet.refund_no||'—'}}</dd>
          </dl>
          <dl class="slip-rows">
            <dt>送件方式</dt><dd>{{delivery[sheet.handling]||sheet.handling}}</dd>
            <dt>包裹单号</dt><dd>{{sheet.incoming||'柜台送件'}}</dd>
            <dt>附件</dt><dd>{{sheet.memo||'—'}}</dd>
          </dl>
        </div>
        <form class="stack" @submit.prevent="commit" v-if="editing">
          <div class="row-between">
            <h3>按实物清点</h3><button type="button" class="btn-link" @click="asListed">按应收填数量</button>
          </div>
          <section class="surface" v-for="(item,i) of rows" :key="item.line">
            <div class="desk-title">
              <h3>{{sheet.items[i].article}} <small class="gloss">{{sheet.items[i].sku}}</small></h3>
              <span>应收 {{qty(sheet.items[i].qty_milli)}} {{sheet.items[i].unit}}</span>
            </div>
            <div class="pad stack">
              <div class="form-grid">
                <label class="field">
                  <span>实收量 · {{sheet.items[i].unit}}</span>
                  <input type="number" min="0" step="0.001" v-model="item.amount" required>
                  <small class="warning" v-if="milli(item.amount)!==sheet.items[i].qty_milli">
                    相差 {{qty(milli(item.amount)-sheet.items[i].qty_milli)}} {{sheet.items[i].unit}}
                  </small>
                </label>
                <label class="field"><span>实收批号</span><input v-model.trim="item.lot" placeholder="按外包装填写"></label>
                <label class="field"><span>生产日期</span><input type="date" v-model="item.made_on"></label>
                <label class="field"><span>有效至</span><input type="date" v-model="item.expires"></label>
                <label class="field"><span>外观</span><input v-model.trim="item.appearance" placeholder="封签、包装与货况"></label>
                <label class="field">
                  <span>验收结论</span>
                  <select v-model="item.kind">
                    <option v-for="([name],k) of dispositions" :key="k" :value="k">{{name}}</option>
                  </select>
                </label>
              </div>
              <label class="field"><span>收货说明</span><input v-model.trim="item.notes"></label>
            </div>
          </section>
          <div class="row-tight wrap">
            <input class="grow" aria-label="本次清点备注" placeholder="本次清点备注" v-model.trim="opinion">
            <button class="btn" type="submit" :disabled="working"><Save :size="15"/>保存实收</button>
          </div>
          <p v-if="changes.length" class="gloss">{{changes.length}} 项未保存。交班以最近保存的数量、批号和货况为准。</p>
          <p v-else-if="balanced" class="attention-line">数量相符，可以办理验退交班。交班后回到收银台办理退款入库。</p>
          <p v-else class="attention-line warn">实物与回执不符，请联系受理店核对。</p>
        </form>
        <div v-else class="grid-wrap">
          <table class="grid-table">
            <thead><tr>
              <th>商品</th><th>实收批号</th><th>货况</th><th class="num">应收</th><th class="num">实收</th><th>去向</th>
            </tr></thead>
            <tbody>
              <tr v-for="r in sheet.items" :key="r.line">
                <td class="nowrap">{{r.article}}<span class="aux mono">{{r.sku}}</span></td>
                <td>{{r.lot||'—'}}<span class="aux" v-if="r.expires">至 {{r.expires}}</span></td>
                <td>{{r.appearance||'—'}}<span class="aux">{{r.notes}}</span></td>
                <td class="num">{{qty(r.qty_milli)}} {{r.unit}}</td>
                <td class="num">{{qty(r.received_milli)}} {{r.unit}}</td>
                <td><StateTag :value="r.result" :terms="dispositions"/></td>
              </tr>
            </tbody>
          </table>
        </div>
        <LogSteps heading="收件与交班记录" :events="events"/>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="sheet">
        <button class="btn" v-if="editing||sheet.state==='sealed'" @click="choice='decline';reason=''">退回</button>
        <button v-if="editing" class="btn-primary" :disabled="!balanced" @click="choice='seal';reason=''">
          <CheckCheck :size="15"/>验退交班
        </button>
        <button class="btn-primary" v-else @click="jump.move('/pos/assistance',{id:sheet.document,tab:'local'})">
          打开柜面回执<ArrowRight :size="15"/>
        </button>
      </template>
    </template>
  </Modal>
  <OfficeNote v-if="choice" :title="choice==='seal'?'验退交班':'退回验退单'" :subtitle="code"
    :confirm="choice==='seal'?'确认交班':'确认退回'" :pending="working" :error="reason"
    :comment="choice==='seal'?'实物清点相符，交柜面办理。':''" @close="choice=undefined" @save="conclude"/>
</template>
