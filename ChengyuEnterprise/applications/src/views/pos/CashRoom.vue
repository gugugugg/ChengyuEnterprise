<script setup lang="ts">
import { computed,ref } from 'vue'
import { Printer, RefreshCw, Download } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { printSheets } from '@/core/paper'
import { saveSheet } from '@/core/export'
import { currency,shop,today } from '@/core/station'
import { storeQuery } from '@/core/catalog'
import { money,signedMoney,fromMinor,timeOf } from '@/core/format'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import ShiftPanel from './ShiftPanel.vue'

interface Channel {
  method:string
  name:string
  net:number
  paid:number
  refunds:number
  change:number
  tenders:number
  credits:number
}
interface Proof {
  id:string
  ref:string
  status:string
  amount:number
  approved:boolean
}

interface Slip {
  id:string
  operator:string
  status:string
  opened_at:string
  closed_at:string|null
  tickets:number
  net:number
  receipts:number
  tenders:number
  opening:number
  drawer:number
  expected:number
  actual:number|null
  over_short:number|null
  channels:Channel[]
  vouchers:Proof[]
  audit:{owner:string; approved:number; pending:number}
  unassigned:string[]
  paper:{lines:{text:string}[]}
  difference:number
  agrees:boolean
}

interface Pack {
  shifts:Slip[]
  count:number
  outstanding:number
  approved:number
  over_short:number
  net:number
}

const props=defineProps<{initial:string}>()
defineEmits<{close:[]}>()
const date=ref(props.initial||today.value)
const chosen=ref('')
const report=ref('')
const {data:pack,loading,error,refresh}=useRead<Pack>('work/cash-reconciliation',
  ()=>({...storeQuery(),date:date.value}),()=>!!date.value)
const selected=computed(()=>pack.value?.shifts.find(s=>s.id===chosen.value)||pack.value?.shifts[0])
function printBag(slips:Slip[]) {
  printSheets(...slips.map(s=>({
    title:'收款核对联',compact:true,
    receipt:s.paper.lines.map(line=>line.text).join('\n'),
  })))
}
function save(data:Pack) {
  const value=(amount:number|null)=>amount===null?'':fromMinor(amount,currency.value)
  saveSheet('现金室_'+shop.value.id+'_'+date.value,
    ['班次','柜员','收退笔数','币种','净销售额','实收','凭证','差异','账存','应有','实点','长短款'],
    data.shifts.map(s=>[s.id,s.operator,s.tickets,currency.value,value(s.net),value(s.tenders),
      value(s.audit.approved),value(s.difference),value(s.expected),value(s.drawer),value(s.actual),value(s.over_short)]))
}
</script>

<template>
  <Modal title="现金室核对" :subtitle="shop.name+'　·　'+currency" size="xl" drawer @close="$emit('close')">
    <div class="stack">
      <div class="row-between wrap">
        <label class="field-inline">开班日期<input type="date" v-model="date" required></label>
        <div class="actions">
          <button class="btn" @click="date=today">今天</button>
          <button class="btn" @click="refresh"><RefreshCw :size="15"/>更新</button>
        </div>
      </div>
      <AsyncState :loading :error :empty="!pack?.count" label="当天无开班记录" @retry="refresh">
        <template v-if="pack">
          <dl class="ribbon">
            <div><dt>班次 / 待核</dt><dd>{{ pack.count }} / {{ pack.outstanding }}</dd></div>
            <div><dt>净销售额</dt><dd>{{ money(pack.net,currency) }}</dd></div>
            <div><dt>凭证核定</dt><dd>{{ money(pack.approved,currency) }}</dd></div>
            <div><dt>长短款</dt><dd :class="{negative:pack.over_short!==0}">{{ signedMoney(pack.over_short,currency) }}</dd></div>
          </dl>
          <div class="tabs compact">
            <button v-for="s in pack.shifts" :key="s.id" :aria-pressed="selected?.id===s.id" @click="chosen=s.id">
              {{ s.operator }} · {{ timeOf(s.opened_at) }}
            </button>
          </div>
          <template v-if="selected">
            <div class="row-between wrap">
              <div class="row-tight wrap">
                <DocRef :code="selected.id" link @open="report=selected.id"/>
                <StateTag :value="selected.status"/>
                <span :class="selected.agrees?'tag green':'tag orange'">{{ selected.agrees?'账款相符':'待核对' }}</span>
              </div>
              <button class="btn btn-small" @click="printBag([selected])"><Printer :size="15"/>本班核对联</button>
            </div>
            <dl class="detail-grid three">
              <div><dt>收退单据 / {{ selected.tickets }} 笔</dt><dd>{{ money(selected.receipts,currency) }}</dd></div>
              <div><dt>各渠道实收</dt><dd>{{ money(selected.tenders,currency) }}</dd></div>
              <div><dt>凭证与销售差异</dt><dd :class="{negative:selected.difference}">{{ signedMoney(selected.difference,currency) }}</dd></div>
              <div><dt>账存现金</dt><dd>{{ money(selected.expected,currency) }}</dd></div>
              <div><dt>应有现金</dt><dd>{{ money(selected.drawer,currency) }}</dd></div>
              <div><dt>实点现金</dt><dd>{{ money(selected.actual,currency) }}</dd></div>
            </dl>
            <p class="gloss" v-if="selected.expected!==selected.drawer">账存与核对联有差异，请打开班报核对备用金存取。</p>
            <div v-if="selected.channels.length" class="grid-wrap line">
              <table class="grid-table">
                <thead><tr>
                  <th>渠道</th><th class="num">收 / 退笔数</th><th class="num">收取</th>
                  <th class="num">退款</th><th class="num">找零</th><th class="num">净收</th>
                </tr></thead>
                <tbody><tr v-for="c in selected.channels" :key="c.method">
                  <td>{{ c.name }}</td><td class="num">{{ c.tenders }} / {{ c.credits }}</td>
                  <td class="num">{{ money(c.paid,currency) }}</td><td class="num">{{ money(c.refunds,currency) }}</td>
                  <td class="num">{{ money(c.change,currency) }}</td><td class="num weight">{{ money(c.net,currency) }}</td>
                </tr></tbody>
              </table>
            </div>
            <div v-if="selected.unassigned.length" class="notch row-tight wrap">
              <strong>缺少凭证</strong><span v-for="id in selected.unassigned" :key="id" class="mono">{{ id }}</span>
            </div>
            <div class="row-between" v-if="selected.vouchers.length">
              <h3>会计凭证清册</h3><span class="gloss">{{ selected.audit.owner }}　·　{{ selected.vouchers.length }} 份</span>
            </div>
            <div class="grid-wrap line" v-if="selected.vouchers.length">
              <table class="grid-table">
                <thead><tr><th>凭证号</th><th>原始单据</th><th>状态</th><th class="num">营业额</th></tr></thead>
                <tbody><tr v-for="v in selected.vouchers" :key="v.id">
                  <td><RouterLink class="btn-link mono" :to="{path:'/hq/vouchers',query:{id:v.id}}">{{ v.id }}</RouterLink></td>
                  <td><DocRef :code="v.ref"/></td><td><StateTag :value="v.status"/></td>
                  <td class="num" :class="{negative:!v.approved}">{{ money(v.amount,currency) }}</td>
                </tr></tbody>
              </table>
            </div>
          </template>
        </template>
      </AsyncState>
    </div>
    <template #actions>
      <template v-if="pack?.count">
        <button class="btn-link" @click="save(pack)"><Download :size="16"/>核对表</button><span class="grow"/>
        <button class="btn" @click="printBag(pack.shifts)"><Printer :size="16"/>全部核对联</button>
      </template>
      <button class="btn-primary" @click="$emit('close')">关闭</button>
    </template>
  </Modal>
  <ShiftPanel v-if="report" :id="report" @close="report=''"/>
</template>

<style scoped>
.ribbon { background:var(--light); border-radius:8px }
</style>
