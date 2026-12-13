<script setup lang="ts">
import { ref, computed } from 'vue'
import { Plus, RefreshCw, ScanLine } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { dailyState, equipment, type Lease, type Day, type Folio, type DailyCheck, type Turnover } from '@/core/mall'
import { today, shop, currency, storeShort } from '@/core/station'
import { money, percent, qty, signedMoney } from '@/core/format'
import { useRead, useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { useAction, notify } from '@/core/notices'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import FolioDrawer from './FolioDrawer.vue'
import SaleReceipt from './SaleReceipt.vue'

const jump=useJump()
const id=ref(jump.read('id'))
const tab=ref(id.value?'folios':'day')
const lease=ref(jump.read('lease'))
const tenant=ref(jump.read('tenant'))
const date=ref(today.value)
const from=ref(today.value)
const to=ref(today.value)
const edition=ref('current')
const sku=ref('')
const source=ref('')
const status=ref('')
const create=ref(false)
const original=ref('')
const memo=ref('')
const ticket=ref<string>()
const {perform,working,reason}=useAction()
const selection=computed(()=>({lease:lease.value,tenant:tenant.value}))
const range=current(()=>({...selection.value,from:from.value,to:to.value}))
const keys=current(()=>({...selection.value,date:date.value,edition:edition.value,source:source.value}))
const leases=useList<Lease>('mall/leases',current(),{size:100})
const day=useRead<Day>('mall/daily',keys,()=>tab.value==='day')
const records=useList<Folio>('mall/folios',current(()=>({...range.value,status:status.value})),{enabled:()=>tab.value==='folios'})
const movements=useList<Turnover>('mall/movements',current(()=>({...range.value,source:source.value,sku:sku.value})),{enabled:()=>tab.value==='lines'})
const check=useRead<DailyCheck>('mall/check-days',range,()=>tab.value==='check')
const pages:Record<string,string>={day:'营业试算',lines:'联营流水',folios:'日报登记',check:'逐日核对'}
function clear(){
  sku.value=lease.value=source.value=status.value=tenant.value=''
  from.value=to.value=date.value=today.value
  jump.consume('lease','tenant')
}
function refresh(){
  if(tab.value==='day')day.refresh()
  if(tab.value==='folios')records.refresh()
  if(tab.value==='lines')movements.refresh()
  if(tab.value==='check')check.refresh()
}
function show(doc:string){
  ticket.value=undefined
  id.value=doc
}
function view(code:string){
  lease.value=code
  from.value=to.value=date.value
  tab.value='lines'
}
function submit(){
  perform(async()=>{
    const record=await issue<Folio>('mall/daily',{...keys.value,
      source:source.value||undefined,lease:lease.value||undefined,tenant:tenant.value||undefined,
      original:original.value||undefined,memo:memo.value,
    })
    create.value=false
    status.value=original.value=memo.value=''
    from.value=to.value=date.value
    tab.value='folios'
    notify('日报送签',record.id)
    show(record.id)
  },true)
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>柜组日报</h1><p>{{storeShort(shop)}}　/　{{currency}}　·　联营营业交接</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="ticket=''"><ScanLine :size="16"/>查小票</button>
        <button class="btn-primary" @click="tab='day';create=true"><Plus :size="16"/>编制日报</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(label,k) in pages" :key="k" @click="tab=k" :aria-pressed="tab===k">{{label}}</button>
      </nav>
      <div class="tools">
        <label v-if="tab==='day'" class="row-tight">营业日 <input v-model="date" type="date"></label>
        <template v-else>
          <label class="row-tight">自 <input v-model="from" type="date"></label>
          <label class="row-tight">至 <input v-model="to" type="date" :min="from"></label>
        </template>
        <select v-model="lease" aria-label="经营柜"><option value="">全场</option>
          <option v-for="r in leases.items.value" :key="r.id" :value="r.id">{{r.external_code}} · {{r.trade_name}}</option>
        </select>
        <input v-model.trim="tenant" aria-label="商户号" placeholder="商户号">
        <select v-if="tab==='day'||tab==='lines'" v-model="source" aria-label="营业来源">
          <option value="">全部来源</option><option value="pos">柜台</option>
          <option value="mobile">移动端</option><option value="kiosk">自助</option>
        </select>
        <input v-if="tab==='lines'" v-model.trim="sku" aria-label="货号" placeholder="货号">
        <select v-if="tab==='day'" v-model="edition" aria-label="收款机">
          <option v-for="(label,k) in equipment" :key="k" :value="k">{{label}}</option>
        </select>
        <select v-if="tab==='folios'" v-model="status" aria-label="签账状态"><option value="">全部状态</option>
          <option v-for="k in ['pending','approved','returned','withdrawn','replaced']" :key="k" :value="k">{{dailyState[k][0]}}</option>
        </select>
        <button class="btn-link" @click="clear">重置</button>
      </div>
      <AsyncState v-if="tab==='day'" :error="day.error.value" :loading="day.loading.value" :empty="!day.data.value?.counters"
        label="未找到该日联营销售" hint="请核对营业日或销售柜组归属。" @retry="day.refresh">
        <template v-if="day.data.value">
          <dl class="paper-band">
            <div><dt>净销售</dt><dd>{{money(day.data.value.totals.net,currency)}}</dd></div>
            <div><dt>原机货款</dt><dd>{{money(day.data.value.totals.payable,currency)}}</dd></div>
            <div><dt>按约试算</dt><dd>{{money(day.data.value.totals.estimated,currency)}}</dd></div>
            <div><dt>差额</dt><dd>{{signedMoney(day.data.value.totals.difference,currency)}}</dd></div>
          </dl>
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr><th>专柜</th><th>合同</th><th class="num">销售</th><th class="num">退货</th><th class="num">扣点</th>
              <th class="num">留存</th><th class="num">原机货款</th><th class="num">合同货款</th><th class="num">差额</th></tr></thead>
            <tbody><tr v-for="r in day.data.value.rows" :key="r.lease+r.contract">
              <td><button class="btn-link" @click="view(r.lease)">{{r.brand}}</button><p class="subtle">{{r.counter}}</p></td>
              <td><button class="stub-number" @click="jump.move('/hq/floor',{id:r.lease})">{{r.contract}}</button></td>
              <td class="num">{{money(r.sales,currency)}}</td><td class="num">{{money(r.refunds,currency)}}</td>
              <td class="num">{{money(r.commission,currency)}}<p class="subtle">{{percent(r.commission_bp)}}</p></td>
              <td class="num">{{money(r.retention,currency)}}</td><td class="num">{{money(r.payable,currency)}}</td>
              <td class="num">{{money(r.estimate.payable,currency)}}</td><td class="num">{{signedMoney(r.variance,currency)}}</td>
            </tr></tbody>
          </table></div>
        </template>
      </AsyncState>
      <RecordSet v-else-if="tab==='lines'" :source="movements" label="无对应销售或退货">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>小票 / 营业日</th><th>柜组</th><th>货品</th><th class="num">分摊</th><th class="num">数量</th>
              <th class="num">净额</th><th class="num">税额</th><th class="num">成本</th></tr></thead>
            <tbody><tr v-for="(r,i) in items" :key="i">
              <td><button class="stub-number" @click="ticket=r.original">{{r.ticket}}</button><p class="subtle">{{r.day}}</p></td>
              <td>{{r.counter}}</td><td>{{r.name}}<p class="subtle">{{r.sku}}</p></td><td class="num">{{percent(r.share_bp)}}</td>
              <td class="num">{{qty(r.quantity)}} {{r.unit}}</td><td class="num">{{money(r.net,currency)}}</td>
              <td class="num">{{money(r.tax,currency)}}</td><td class="num">{{money(r.cost,currency)}}</td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-else-if="tab==='folios'" :source="records" label="还没有登记的日报">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>营业日报</th><th>联次</th><th>机型</th><th class="num">柜数</th><th class="num">净额</th><th>编制</th><th>签账</th><th></th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="btn-link" @click="show(r.id)">{{r.title}}</button><p class="subtle mono">{{r.id}}</p></td>
              <td>{{r.cycle}}</td><td>{{equipment[r.edition]||r.edition}}</td>
              <td class="num">{{r.counters}}</td><td class="num">{{money(r.net,currency)}}</td><td>{{r.creator}}</td>
              <td><StateTag :value="r.status" :terms="dailyState"/></td><td><button class="btn-link" @click="show(r.id)">查办</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <AsyncState v-else :error="check.error.value" :loading="check.loading.value" :empty="!check.data.value?.rows.length"
        label="期间未发生柜组业务" @retry="check.refresh">
        <div class="grid-wrap"><table class="grid-table">
          <thead><tr><th>营业日</th><th>经营登记</th><th>签回单</th><th>核对</th><th class="num">收银净额</th><th class="num">签回净额</th>
            <th class="num">差额</th><th class="num">票数差</th></tr></thead>
          <tbody><tr v-for="r in check.data.value?.rows" :key="r.date+r.lease">
            <td>{{r.date}}</td><td>{{r.lease}}</td>
            <td><p v-for="key in r.folios" :key="key"><button class="stub-number" @click="show(key)">{{key}}</button></p></td>
            <td><StateTag :value="r.state" :terms="dailyState"/></td><td class="num">{{money(r.till.net,currency)}}</td>
            <td class="num">{{money(r.reported.net,currency)}}</td><td class="num">{{signedMoney(r.differences.net,currency)}}</td>
            <td class="num">{{r.differences.tickets}}</td>
          </tr></tbody>
        </table></div>
      </AsyncState>
    </div>
    <Modal v-if="create" title="编制联营日报" :subtitle="shop.name" submit="确认送签" :pending="working"
      :error="reason||day.error.value" @close="create=false" @submit="submit">
      <div class="stack">
        <label class="field"><span>营业日</span><input v-model="date" type="date" required></label>
        <dl class="slip-rows">
          <dt>所选范围</dt><dd>{{tenant||'全部商户'}}　{{lease||'全场'}}　{{source||'全部来源'}}</dd>
          <dt>收款机</dt><dd>{{equipment[edition]}}</dd>
          <dt>柜数</dt><dd>{{day.data.value?.counters}}</dd>
          <dt>销售净额</dt><dd>{{money(day.data.value?.totals.net,currency,true)}}</dd>
        </dl>
        <label class="field"><span>改报原单号</span><input v-model.trim="original" placeholder="首次编报留空"></label>
        <label class="field"><span>编报说明</span><textarea rows="2" v-model.trim="memo"></textarea></label>
      </div>
    </Modal>
    <FolioDrawer v-if="id" :key="id" :id="id" @changed="refresh" @close="id='';jump.consume('id')" @open="show"/>
    <SaleReceipt v-if="ticket!==undefined" :initial="ticket" @close="ticket=undefined" @show="show"/>
  </section>
</template>
