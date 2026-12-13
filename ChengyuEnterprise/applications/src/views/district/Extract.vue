<script setup lang="ts">
import { computed, ref } from 'vue'
import { BookOpenCheck, CircleAlert, CheckCircle2 } from 'lucide-vue-next'
import { type Assignment, routeNames } from '@/core/agency'
import { bookName, current, display, issue, shortName, type Book } from '@/core/district'
import type { Currency } from '@/core/format'
import { useRead, useList } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import LogSteps from '@/shared/LogSteps.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import SlipData from '@/shared/SlipData.vue'
import StateTag from '@/shared/StateTag.vue'

interface Line {
  field:string
  title:string
  branch?:string|number
  region?:string|number
  gap?:number
  equal:boolean
}
interface Lookup {
  seat:Assignment
  branch?:Record<string,unknown>
  region?:Record<string,unknown>
  comparison:Line[]
  discrepancies:number
  source:string
  pending:boolean
}
interface Access {
  issuer:string
  notes:string
  submitted:string
  result:{flow:string;differences:Line[]}
}
const props=defineProps<{book:Book;code:string;home:string;unit:Currency}>()
const emit=defineEmits<{close:[]}>()
const jump=useJump()
const base=computed(()=>'agency/lookup/'+props.book+'/'+encodeURIComponent(props.code))
const {data:copy,loading,error,refresh}=useRead<Lookup>(base,current(()=>({home:props.home})))
const panel=ref<'summary'|'branch'|'region'|'log'>('summary')
const history=useList<Access>('agency/history',current(()=>({
  reference:props.code,home:props.home,source:props.book,role:'lookup',
})),{size:50,enabled:()=>panel.value==='log'})
const log=computed(()=>history.items.value.map(x=>({
  what:(x.result.flow==='branch'?'门店原件':'地区存根')+' · '+x.result.differences.length+' 处差异',
  who:x.issuer, note:x.notes,when:x.submitted,
})))
const reading=computed(()=>panel.value==='branch'?copy.value?.branch:copy.value?.region)
const writing=ref(false)
const {perform,working,reason}=useAction()
const amounts=new Set(['net','discount','tax','refunded','remaining','balance','lifetime_spend','debit','credit','cost'])
const names:Record<string,string>={
  balance:'储值余额',available_milli:'可用',available:'可退金额',remaining:'剩余可退',redeemed:'已兑换',
  ticket:'原票号',event_id:'事件',business_day:'业务日',shift_no:'班次',coupons:'券',
  paid_at:'实付于',held:'预占金额',held_milli:'占用数',held_value:'占用金额',applications:'办理记录',
  run_id:'交接期',entries:'收发记录',by_kind:'按业务汇总',using:'营业点',actions:'笔数',latest:'最近变更',
  scope_id:'范围',warehouse:'作业仓',change_due:'找零',outlet:'受理店',expires_at:'有效至',customer:'顾客',
  voucher:'凭证',paid:'已付',operator:'经办人',transfer_no:'流水号',slip:'凭单',operation:'业务流水',
}
function cell(line:Line,v?:string|number) {
  const key=line.field
  const fmt=amounts.has(key)?'money':key.endsWith('_milli')?'quantity':typeof v==='number'?'integer':''
  return display(v,fmt,props.unit)
}
function save(note:string) {
  perform(async()=>{
    await issue(base.value+'/note',{home:props.home,note})
    notify('已留调阅意见',props.code)
    writing.value=false
    panel.value='log'
    await history.refresh()
  },true)
}
</script>

<template>
  <Modal :title="bookName(book)+' · '+shortName(home)" :subtitle="code" size="lg" drawer @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="copy" class="stack">
        <div class="row-between wrap">
          <span class="row-tight">
            <StateTag :terms="routeNames" :value="copy.seat.route"/>
            {{copy.seat.office||shortName(home)}} {{copy.seat.clerk}}
          </span>
          <strong>{{copy.source==='central'?'按地区存根':'按门店原件'}}办理</strong>
        </div>
        <p v-if="copy.pending" class="attention-line warn">地区尚未收件，请核对本店最近一次递送。</p>
        <div class="tabs">
          <button :aria-pressed="panel==='summary'" @click="panel='summary'">两侧核对</button>
          <button :aria-pressed="panel==='branch'" :disabled="!copy.branch" @click="panel='branch'">门店原件</button>
          <button :aria-pressed="panel==='region'" :disabled="!copy.region" @click="panel='region'">地区存根</button>
          <button :aria-pressed="panel==='log'" @click="panel='log'">调阅意见</button>
        </div>
        <template v-if="panel==='summary'">
          <div class="row-tight" :class="copy.discrepancies?'warning':'success'">
            <CircleAlert v-if="copy.discrepancies" :size="18"/><CheckCircle2 v-else :size="18"/>
            {{copy.comparison.length}} 个核对项 · {{copy.discrepancies}} 处差异
          </div>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>核对项</th><th class="num">门店</th><th class="num">地区</th><th class="num">相差</th></tr></thead>
              <tbody>
                <tr v-for="row of copy.comparison" :key="row.field">
                  <td class="nowrap">{{row.title}}</td>
                  <td class="num">{{cell(row,row.branch)}}</td><td class="num">{{cell(row,row.region)}}</td>
                  <td class="num" :class="{'warning':!row.equal}">
                    {{row.equal?'一致':row.gap==null?'不一致':cell(row,row.gap)}}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="gloss">金额以 {{unit}} 列示。差额按地区数减门店数。</p>
        </template>
        <AsyncState v-else-if="panel==='log'" :loading="history.loading.value" :error="history.error.value"
            :empty="!log.length" label="本店尚未记录调阅意见" @retry="history.refresh">
          <LogSteps :events="log"/>
        </AsyncState>
        <SlipData v-else-if="reading" :data="reading" :unit="unit" :fields="names"/>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="book==='sales' && copy?.region" class="btn" @click="jump.move('/hq/returns',{ticket:code})">查看退货受理</button>
      <button v-if="copy" class="btn-primary" @click="writing=true"><BookOpenCheck :size="16"/>留意见</button>
    </template>
  </Modal>
  <OfficeNote v-if="writing" title="留调阅意见" :subtitle="code" :pending="working" :error="reason"
    @save="save" @close="writing=false" />
</template>
