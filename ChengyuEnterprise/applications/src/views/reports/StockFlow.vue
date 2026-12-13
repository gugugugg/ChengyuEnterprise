<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Download } from 'lucide-vue-next'
import { depotCurrency,depotId,today } from '@/core/station'
import { numeric,money,fromMinor,percent,qty,shiftDays,shortDate } from '@/core/format'
import { useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import { useJump } from '@/core/params'
import { saveSheet } from '@/core/export'
import DateRange from '@/shared/DateRange.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'
import Modal from '@/shared/Modal.vue'
import { depotQuery } from '../stock/stock'

interface Turnover {
  code:string
  name:string
  last_sale:string|null
  last_purchase:string|null
  products:number
  opening_milli:number
  closing_milli:number
  opening:number
  closing:number
  received:number
  issued:number
  in_milli:number
  out_milli:number
  sale_milli:number
  sale_cost:number
  purchase_milli:number
  transfer_milli:number
  average_milli:number
  average:number
  reconcile_milli:number
  reprice:number
  turns_bp:number|null
  turn_days:number|null
  cover_days:number|null
  shrinkage:number
  shrinkage_bp:number|null
  documents:number
  operations:{kind:string;name:string;qty_milli:number;amount:number;entries:number}[]
}
const {read}=useJump()
const group=ref(read('group','category'))
const from=ref(read('from',shiftDays(today.value,-29)))
const to=ref(read('to',today.value))
const screen=ref('cost')
const panes:Record<string,string>={cost:'金额',quantity:'数量',turn:'周转与损耗'}
const scope=ref('')
const fields:Record<string,string>={category:'商品部门',supplier:'供应商',sku:'商品',brand:'品牌',origin:'产地',unit:'单位',bin:'货位'}
const sort=ref('sale_cost')
const ranking:Record<string,string>={
  sale_cost:'销售成本',closing:'期末金额',average:'日均余额',turns_bp:'周转次数',cover_days:'可销天数',shrinkage:'损耗金额',documents:'流水条数',
}
const coverage=ref(7)
const ascending=ref(false)
const detail=ref<Turnover>()
const {data,error,loading,refresh}=useRead<{rows:Turnover[];totals:Turnover}>('reports/inventory/flow',()=>({
  ...depotQuery(),from:from.value,to:to.value,group:group.value,sort:sort.value,order:ascending.value?'asc':'desc',
  status:scope.value,coverage:coverage.value,
}),()=>Boolean(from.value&&to.value&&from.value<=to.value&&coverage.value>0))
const total=computed(()=>data.value?.totals)
const {page,size,portion,count}=useRows(()=>data.value?.rows||[])
watch(data,()=>page.value=1)
const times=(bp:number|null)=>bp==null?'—':numeric(bp/10000)
const cost=(n:number)=>money(n,depotCurrency.value)
function download() {
  const amount=(n:number)=>fromMinor(n,depotCurrency.value)
  saveSheet('进销存_'+depotId.value+'_'+from.value+'_'+to.value,[
    '编号',fields[group.value],'品项','期初数量','收入数量','发出数量','期末数量','日均数量','净售出','净采购','净调拨','数量差',
    '本位币','期初金额','收入金额','发出金额','调整额','期末金额','日均金额','销售成本','损耗金额','损耗率',
    '周转次数','周转天数','可销天数','最后销售','最后进货','流水条数',
  ],(data.value?.rows||[]).map(r=>[
    r.code,r.name,r.products,r.opening_milli/1000,r.in_milli/1000,r.out_milli/1000,r.closing_milli/1000,r.average_milli/1000,
    r.sale_milli/1000,r.purchase_milli/1000,r.transfer_milli/1000,r.reconcile_milli/1000,
    depotCurrency.value,amount(r.opening),amount(r.received),amount(r.issued),amount(r.reprice),amount(r.closing),amount(r.average),
    amount(r.sale_cost),amount(r.shrinkage),percent(r.shrinkage_bp),times(r.turns_bp),r.turn_days,r.cover_days,r.last_sale,r.last_purchase,r.documents,
  ]))
}
</script>

<template>
  <div class="tools">
    <DateRange v-model:from="from" v-model:to="to" presets/>
    <select v-model="group" aria-label="进销存分组"><option v-for="(name,key) in fields" :key="key" :value="key">{{ name }}</option></select>
    <select v-model="scope" aria-label="周转情况">
      <option value="">全部分组</option><option value="unsold">有库存无动销</option>
      <option value="short">覆盖不足</option><option value="exception">账项有调整</option>
    </select>
    <label class="field-inline" v-if="scope==='short'"><input v-model.number="coverage" type="number" min="1">天</label>
    <span class="grow"/><button class="btn" :disabled="!count" @click="download"><Download :size="16"/>导出进销存</button>
  </div>
  <AsyncState :loading="loading" :error="error" :empty="!count" :label="!data?'请检查日期和天数':'没有符合条件的记录'" @retry="refresh">
    <dl class="ribbon" v-if="total">
      <div><dt>全仓期初</dt><dd>{{ cost(total.opening) }}</dd></div>
      <div><dt>本期收入</dt><dd>{{ cost(total.received) }}</dd></div>
      <div><dt>本期发出</dt><dd>{{ cost(total.issued) }}</dd></div>
      <div><dt>全仓期末</dt><dd>{{ cost(total.closing) }}</dd></div>
      <div><dt>周转天数</dt><dd>{{ numeric(total.turn_days) }}</dd></div>
    </dl>
    <div class="tools">
      <div class="segments"><button v-for="(v,k) in panes" :key="k" :aria-pressed="screen===k" @click="screen=k">{{ v }}</button></div>
      <span class="grow"/><label class="field-inline">排序<select v-model="sort" aria-label="周转排序">
        <option v-for="(v,k) in ranking" :key="k" :value="k">{{ v }}</option>
      </select></label>
      <button class="btn" @click="ascending=!ascending">{{ ascending?'升序':'降序' }}</button>
    </div>
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr><th>{{ fields[group] }}</th><th class="num">品项</th>
          <template v-if="screen==='turn'">
            <th class="num">销售成本</th><th class="num">日均库存额</th><th class="num">周转次数</th><th class="num">周转天数</th>
            <th class="num">可销天数</th><th class="num">损耗金额</th><th class="num">损耗率</th>
          </template>
          <template v-else>
            <th class="num">期初</th><th class="num">收入</th><th class="num">发出</th><th class="num">调整</th><th class="num">期末</th>
            <th class="num">日均</th><th class="num">{{ screen==='cost'?'销售成本':'销售净量' }}</th>
          </template>
          <th class="stick fit">流水</th>
        </tr></thead>
        <tbody><tr v-for="r in portion" :key="r.code">
          <td><button class="btn-link" @click="detail=r">{{ r.name }}</button><span class="aux mono" v-if="r.name!==r.code">{{ r.code }}</span></td>
          <td class="num">{{ numeric(r.products) }}</td>
          <template v-if="screen==='cost'">
            <td class="num">{{ cost(r.opening) }}</td><td class="num">{{ cost(r.received) }}</td><td class="num">{{ cost(r.issued) }}</td>
            <td class="num">{{ cost(r.reprice) }}</td><td class="num weight">{{ cost(r.closing) }}</td>
            <td class="num">{{ cost(r.average) }}</td><td class="num">{{ cost(r.sale_cost) }}</td>
          </template>
          <template v-else-if="screen==='quantity'">
            <td class="num">{{ qty(r.opening_milli) }}</td><td class="num">{{ qty(r.in_milli) }}</td><td class="num">{{ qty(r.out_milli) }}</td>
            <td class="num">{{ qty(-r.reconcile_milli) }}</td><td class="num weight">{{ qty(r.closing_milli) }}</td>
            <td class="num">{{ qty(r.average_milli) }}</td><td class="num">{{ qty(r.sale_milli) }}</td>
          </template>
          <template v-else>
            <td class="num">{{ cost(r.sale_cost) }}</td><td class="num">{{ cost(r.average) }}</td><td class="num">{{ times(r.turns_bp) }}</td>
            <td class="num">{{ numeric(r.turn_days) }}</td><td class="num">{{ numeric(r.cover_days) }}</td>
            <td class="num">{{ cost(r.shrinkage) }}</td><td class="num">{{ percent(r.shrinkage_bp) }}</td>
          </template>
          <td class="stick fit"><button class="btn-link" @click="detail=r">{{ numeric(r.documents) }} 条</button></td>
        </tr></tbody>
      </table>
    </div>
    <Pager v-model="page" v-model:size="size" :total="count"/>
  </AsyncState>
  <Modal v-if="detail" :title="detail.name+' · 收发构成'" :subtitle="from+' 至 '+to+'　'+depotCurrency" size="lg" @close="detail=undefined">
    <div class="stack-wide">
      <dl class="detail-grid three">
        <div><dt>期末数量</dt><dd>{{ qty(detail.closing_milli) }}</dd></div>
        <div><dt>采购净量</dt><dd>{{ qty(detail.purchase_milli) }}</dd></div>
        <div><dt>调拨净入</dt><dd>{{ qty(detail.transfer_milli) }}</dd></div>
        <div><dt>期内最后销售</dt><dd>{{ shortDate(detail.last_sale) }}</dd></div>
        <div><dt>期内最后进货</dt><dd>{{ shortDate(detail.last_purchase) }}</dd></div>
        <div><dt>期末可销天数</dt><dd>{{ numeric(detail.cover_days) }}</dd></div>
      </dl>
      <div class="grid-wrap line" v-if="detail.operations.length">
        <table class="grid-table">
          <thead><tr><th>业务分类</th><th class="num">流水条数</th><th class="num">数量</th><th class="num">金额</th></tr></thead>
          <tbody><tr v-for="o in detail.operations" :key="o.kind">
            <td>{{ o.name }}</td><td class="num">{{ numeric(o.entries) }}</td><td class="num">{{ qty(o.qty_milli) }}</td><td class="num">{{ cost(o.amount) }}</td>
          </tr></tbody>
        </table>
      </div>
      <p v-else class="subtle">此期间没有收发记录</p>
      <RouterLink v-if="group==='sku'" class="btn-link" :to="{path:'/hq/inventory',query:{detail:detail.code}}">查看商品库存</RouterLink>
    </div>
  </Modal>
</template>
