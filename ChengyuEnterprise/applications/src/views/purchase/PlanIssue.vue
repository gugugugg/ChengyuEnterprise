<script setup lang="ts">
import { computed,ref } from 'vue'
import { post } from '@/core/rpc'
import { useAction } from '@/core/notices'
import { operator } from '@/core/station'
import { type Currency,qty,money,numeric } from '@/core/format'
import { useRows } from '@/core/slice'
import { planDoc,type Plan } from './planning'
import Pager from '@/shared/Pager.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

interface Note {
  count:number
  lines:number
  total:number
  quantity_milli:number
  batches:{
    arrival:string
    kind:string
    party:string
    name:string
    items:number
    currency:Currency
    qty_milli:number
    total:number
    plan_amount:number
    shortage:string[]
    lines:{sku:string;name:string;cost:number;qty_milli:number;unit:string;amount:number}[]
  }[]
}
const props=defineProps<{plan:Plan;positions:number[]}>()
const emit=defineEmits<{close:[];issued:[plan:Plan]}>()
const {working,reason,perform}=useAction()
const note=ref<Note>()
const notes=ref('')
const courier=ref('')
const open=ref('')
const {portion,size,page,count}=useRows(()=>note.value?.batches||[],10)
const transfers=computed(()=>note.value?.batches.some(b=>b.kind==='transfer'))
const criteria={operator:operator.value,lines:props.positions.map(position=>({position}))}
function preview() {
  perform(async()=>{
    note.value=await post<Note>(planDoc(props.plan,'dispatch-note'),criteria)
  },true)
}
function release() {
  perform(async()=>{
    const final=await post<Plan>(planDoc(props.plan,'release'),{...criteria,notes:notes.value,courier:courier.value})
    emit('issued',final)
  },true)
}
preview()
</script>

<template>
  <Modal title="核对下发单据" :subtitle="plan.id+'　·　'+(positions.length?'已选明细':'全部未办明细')" submit="确认下发"
    size="xl" :pending="working" :error="note?reason:''" :disabled="!count" @close="$emit('close')" @submit="release">
    <AsyncState :error="!note?reason:''" :loading="working&&!note" :empty="!count" label="没有可办理的剩余数量" @retry="preview">
      <div v-if="note" class="stack-wide">
        <dl class="detail-grid three">
          <div><dt>预计单据</dt><dd>{{ numeric(note.count) }} 张 · {{ numeric(note.lines) }} 行</dd></div>
          <div><dt>合计数量</dt><dd>{{ qty(note.quantity_milli) }}</dd></div>
          <div><dt>计划金额 · {{ plan.currency }}</dt><dd>{{ money(note.total,plan.currency) }}</dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>业务</th><th>供货方</th><th>交期</th><th class="num">明细行</th>
              <th class="num">数量</th><th class="num">原币金额</th><th class="num">折合 {{ plan.currency }}</th></tr></thead>
            <tbody><template v-for="b in portion" :key="b.party+b.arrival">
              <tr><td>{{ b.kind==='purchase'?'采购':'调拨' }}</td>
                <td><button type="button" class="btn-link" @click="open=open===b.party+b.arrival?'':b.party+b.arrival">{{ b.name }}</button>
                  <span class="aux warning" v-if="b.shortage.length">调出仓缺货 {{ b.shortage.join('、') }}</span></td>
                <td>{{ b.arrival }}</td><td class="num">{{ b.items }}</td><td class="num">{{ qty(b.qty_milli) }}</td>
                <td class="num">{{ money(b.total,b.currency) }} {{ b.currency }}</td><td class="num weight">{{ money(b.plan_amount,plan.currency) }}</td>
              </tr>
              <template v-if="open===b.party+b.arrival">
                <tr v-for="r in b.lines" :key="r.sku" class="subline">
                  <td/><td>{{ r.name }}</td><td>{{ r.sku }}</td><td/>
                  <td class="num">{{ qty(r.qty_milli) }} {{ r.unit }}</td><td class="num">{{ money(r.amount,b.currency) }}</td><td/>
                </tr>
              </template>
            </template></tbody>
          </table>
        </div>
        <Pager v-if="count>size" v-model="page" v-model:size="size" :total="count"/>
        <label v-if="transfers" class="field">调拨承运人<input v-model.trim="courier" placeholder="车班或承运方"></label>
        <label class="field">单据备注<input v-model.trim="notes" :placeholder="plan.name"></label>
      </div>
    </AsyncState>
  </Modal>
</template>

<style scoped>
.subline td { font-size:13px; background:var(--mist); color:var(--quiet) }
</style>
