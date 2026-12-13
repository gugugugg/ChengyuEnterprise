<script setup lang="ts">
import { computed,ref } from 'vue'
import { Pencil,Plus,Undo2 } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { notify } from '@/core/notices'
import { storeForm,storeQuery } from '@/core/catalog'
import { payments,movementNames } from '@/core/labels'
import { currency,refreshStatus,shopId,storeName,warehouseName,workstation } from '@/core/station'
import { money,qty,stamp,percent,signedMoney } from '@/core/format'
import {
  type Receipt,type SaleEvent,type SaleLinks,type TaxSummary,
  serviceState,claims,canReturn,saleEvents,adjustable,printReceipt,
} from '@/core/trade'
import Ask from '@/shared/Ask.vue'
import AsyncState from '@/shared/AsyncState.vue'
import DevicePrint from '@/shared/DevicePrint.vue'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import ReturnForm from './ReturnForm.vue'
import PaymentChange from './PaymentChange.vue'
import ServiceForm from './ServiceForm.vue'

const props=defineProps<{id:string;action?:string}>()
const emit=defineEmits<{close:[];changed:[];sale:[id:string];refund:[id:string];service:[id:string]}>()
const view=ref('lines')
const operation=ref(props.action||'')
const {data:ticket,error,loading,refresh}=useRead<Receipt>(doc('orders',props.id),storeQuery)
const {data:tax,loading:taxing,error:taxError,refresh:readTax}=useRead<TaxSummary>(
  doc('orders',props.id,'breakdown'),storeQuery,()=>view.value==='tax')
const {data:log,loading:reading,error:logError,refresh:readLog}=useRead<SaleEvent[]>(
  doc('orders',props.id,'timeline'),storeQuery,()=>view.value==='log')
const {data:links,loading:linking,error:linkError,refresh:readLinks}=useRead<SaleLinks>(
  doc('orders',props.id,'links'),storeQuery,()=>view.value==='links')
const office=computed(()=>workstation.role==='hq')
const correctable=computed(()=>{
  const r=ticket.value
  return r&&r.store_id===shopId.value&&!r.refunded&&!r.change&&r.payments.some(p=>adjustable.includes(p.method))
})
function changed(row?:Receipt) {
  operation.value=''
  if (row) ticket.value=row
  else refresh()
  if (view.value==='log') readLog()
  if (view.value==='links') readLinks()
  refreshStatus().catch(()=>{})
  emit('changed')
}
async function note(message:string) {
  log.value=await post<SaleEvent[]>(doc('orders',props.id,'remark'),{...storeForm(),message})
  notify('备注已添加',props.id)
  view.value='log'
}
function service(id:string) {
  changed()
  emit('service',id)
}
function follow(id:string) {
  changed()
  emit('refund',id)
}
function exchange(id:string) {
  changed()
  emit('sale',id)
}
</script>

<template>
  <Modal drawer title="小票详情" size="lg" :subtitle="id" @close="emit('close')">
    <AsyncState :loading="loading&&!ticket" :error="error" @retry="refresh">
      <div v-if="ticket" class="stack-wide">
        <div class="row-between wrap">
          <div class="row-tight"><StateTag :value="ticket.status"/><span>{{ storeName(ticket.store_id) }}</span></div>
          <DocRef :code="ticket.id" label="小票号"/>
        </div>
        <dl class="ribbon">
          <div><dt>实收 · {{ ticket.currency }}</dt><dd>{{ money(ticket.net,ticket.currency,true) }}</dd></div>
          <div><dt>优惠</dt><dd>{{ money(ticket.discount,ticket.currency) }}</dd></div>
          <div><dt>已退</dt><dd>{{ money(ticket.refunded,ticket.currency) }}</dd></div>
          <div><dt>净销售</dt><dd>{{ money(ticket.net-ticket.refunded,ticket.currency) }}</dd></div>
        </dl>
        <dl class="detail-grid three">
          <div><dt>交易时间</dt><dd>{{ stamp(ticket.created_at) }}</dd></div>
          <div><dt>收银员</dt><dd>{{ ticket.operator }}</dd></div>
          <div><dt>会员编号</dt><dd>
            <RouterLink v-if="ticket.member_id" class="btn-link mono" :to="{path:'/'+workstation.role+'/members',query:{id:ticket.member_id}}">{{ ticket.member_id }}</RouterLink>
            <span v-else>非会员</span>
          </dd></div>
          <div><dt>班次</dt><dd>
            <RouterLink v-if="ticket.shift_id" class="btn-link mono" :to="{path:office?'/hq/shifts':'/pos/shift',query:{id:ticket.shift_id}}">{{ ticket.shift_id }}</RouterLink>
            <span v-else>—</span>
          </dd></div>
          <div><dt>原金额</dt><dd>{{ money(ticket.gross,ticket.currency) }}</dd></div>
          <div><dt>含税额</dt><dd>{{ money(ticket.tax,ticket.currency) }}</dd></div>
        </dl>
        <div class="tabs compact">
          <button :aria-pressed="view==='lines'" @click="view='lines'">商品与收款</button>
          <button :aria-pressed="view==='tax'" @click="view='tax'">价税明细</button>
          <button :aria-pressed="view==='links'" @click="view='links'">关联单据</button>
          <button :aria-pressed="view==='log'" @click="view='log'">操作记录</button>
        </div>
        <template v-if="view==='lines'">
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr><th>商品</th><th class="num">单价</th><th class="num">数量</th><th class="num">折让</th><th class="num">实收</th><th class="num">已退数量</th></tr></thead>
              <tbody>
                <tr v-for="r in ticket.lines" :key="r.position">
                  <td>{{ r.name }}<span class="aux">{{ r.sku }} · {{ r.unit }}</span></td>
                  <td class="num">{{ money(r.price,ticket.currency) }}</td>
                  <td class="num">{{ qty(r.qty_milli) }}</td>
                  <td class="num">{{ money(r.discount,ticket.currency) }}</td>
                  <td class="num weight">{{ money(r.net,ticket.currency) }}</td>
                  <td class="num">{{ r.returned_milli?qty(r.returned_milli):'—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="stack-tight" v-if="ticket.offers.length">
            <h3>优惠明细</h3>
            <div v-for="offer in ticket.offers" :key="offer.id" class="row-between">
              <span>{{ offer.name }}　<DocRef v-if="offer.coupon" :code="offer.coupon" label="券号"/></span>
              <span class="accent">{{ money(-offer.amount,ticket.currency) }}</span>
            </div>
          </div>
          <div class="stack">
            <div class="row-between"><h3>收款记录</h3>
              <button class="btn-link" v-if="correctable" @click="operation='correct'"><Pencil :size="14"/>更正收款方式</button>
            </div>
            <div v-for="(p,i) in ticket.payments" :key="i" class="row-between">
              <span>{{ payments[p.method] }}　<span class="gloss">{{ p.reference }}</span></span>
              <strong>{{ money(p.amount,ticket.currency,true) }}</strong>
            </div>
            <div class="row-between" v-if="ticket.change"><span>找零</span><span>{{ money(-ticket.change,ticket.currency,true) }}</span></div>
            <p class="gloss" v-if="!ticket.payments.length">零元结算</p>
          </div>
        </template>
        <AsyncState v-if="view==='tax'" :loading="taxing" :error="taxError" @retry="readTax">
          <RouterLink class="btn-link" v-if="office&&ticket.store_id===shopId" :to="{path:'/hq/invoices',query:{ticket:id,new:'1'}}">小票开票</RouterLink>
          <div class="grid-wrap line" v-if="tax">
            <table class="grid-table">
              <thead><tr><th>税率</th><th class="num">折让</th><th class="num">不含税</th><th class="num">税额</th><th class="num">价税合计</th></tr></thead>
              <tbody><tr v-for="r in tax.rates" :key="r.tax_bp">
                <td>{{ percent(r.tax_bp) }}</td><td class="num">{{ money(r.discount,ticket.currency) }}</td>
                <td class="num">{{ money(r.ex_tax,ticket.currency) }}</td><td class="num">{{ money(r.tax,ticket.currency) }}</td>
                <td class="num">{{ money(r.net,ticket.currency) }}</td>
              </tr></tbody>
              <tfoot><tr>
                <td>合计</td><td class="num">{{ money(tax.discount,ticket.currency) }}</td>
                <td class="num">{{ money(tax.total-tax.tax,ticket.currency) }}</td><td class="num">{{ money(tax.tax,ticket.currency) }}</td>
                <td class="num">{{ money(tax.total,ticket.currency) }}</td>
              </tr></tfoot>
            </table>
          </div>
        </AsyncState>
        <AsyncState v-if="view==='links'" :loading="linking" :error="linkError" @retry="readLinks">
          <template v-if="links">
            <section v-if="links.refunds.length" class="stack">
              <h3>退货单</h3>
              <div v-for="r in links.refunds" :key="r.id" class="row-between wrap">
                <DocRef :code="r.id" link @open="emit('refund',r.id)"/>
                <span class="gloss">{{ stamp(r.created_at) }}　{{ r.reason }}</span>
                <strong>{{ money(r.amount,r.currency,true) }}</strong>
              </div>
            </section>
            <section v-if="links.cases.length" class="stack">
              <h3>售后工单</h3>
              <div class="row-between wrap" v-for="r in links.cases" :key="r.id">
                <DocRef :code="r.id" link @open="emit('service',r.id)"/>
                <span>{{ claims[r.kind] }} · {{ r.customer }}</span>
                <StateTag :terms="serviceState" :value="r.status"/>
              </div>
            </section>
            <section v-if="links.changes.length" class="stack">
              <h3>收款更正</h3>
              <div class="row-between wrap" v-for="r in links.changes" :key="r.id">
                <div><DocRef :code="r.id"/><span class="aux">{{ r.operator }} · {{ stamp(r.created_at) }}</span></div>
                <span>{{ payments[r.old_value] }} → {{ payments[r.new_value] }}</span>
                <span class="gloss">{{ r.reason }}</span>
              </div>
            </section>
            <section v-if="links.invoices.length" class="stack">
              <h3>关联发票</h3>
              <div class="row-between wrap" v-for="r in links.invoices" :key="r.id">
                <RouterLink v-if="office" class="btn-link mono" :to="{path:'/hq/invoices',query:{id:r.id}}">{{ r.id }}</RouterLink>
                <DocRef v-else :code="r.id"/><span>{{ r.title }}</span>
                <strong>{{ money(r.total,ticket.currency,true) }}</strong><StateTag :value="r.status"/>
              </div>
            </section>
            <section v-if="links.vouchers.length&&office" class="stack">
              <h3>记账凭证</h3>
              <div class="row-between wrap" v-for="r in links.vouchers" :key="r.id">
                <RouterLink class="btn-link mono" :to="{path:'/hq/vouchers',query:{id:r.id}}">{{ r.id }}</RouterLink>
                <span>{{ r.memo }}</span><StateTag :value="r.status"/>
              </div>
            </section>
            <div class="grid-wrap line" v-if="links.stock.length">
              <table class="grid-table">
                <thead><tr><th>出入库流水</th><th>仓库</th><th>货号</th><th>事由</th><th class="num">数量</th></tr></thead>
                <tbody><tr v-for="r in links.stock" :key="r.id">
                  <td><DocRef :code="r.id"/></td><td>{{ warehouseName(r.warehouse_id) }}</td>
                  <td>{{ r.sku }}</td><td>{{ movementNames[r.kind]||r.kind }}</td><td class="num">{{ qty(r.delta_milli) }}</td>
                </tr></tbody>
              </table>
            </div>
          </template>
        </AsyncState>
        <AsyncState v-if="view==='log'" :loading="reading" :error="logError" @retry="readLog">
          <div v-for="r in log" :key="r.seq" class="row-between wrap">
            <div>
              <strong>{{ saleEvents[r.action]||r.action }}　{{ r.description }}</strong>
              <span class="aux">{{ stamp(r.happened) }} · {{ r.operator }} · {{ storeName(r.store_id) }}</span>
            </div>
            <div class="row-tight"><DocRef v-if="r.related_id" :code="r.related_id"/>
              <span v-if="r.value" class="num">{{ signedMoney(r.value,ticket.currency) }}</span>
            </div>
          </div>
        </AsyncState>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="ticket">
        <button class="btn-link" @click="operation='note'"><Plus :size="15"/>备注</button>
        <span class="grow"/>
        <DevicePrint template="sale" :id="id" label="补打小票" @paper="printReceipt(ticket)"/>
        <button class="btn" @click="operation='service'">售后登记</button>
        <button v-if="canReturn(ticket)&&currency===ticket.currency" class="btn-primary" @click="operation='return'"><Undo2 :size="15"/>退换货</button>
        <button v-else class="btn" @click="emit('close')">关闭</button>
      </template>
    </template>
  </Modal>
  <template v-if="ticket">
    <Ask v-if="operation==='note'" title="添加订单备注" submit="保存备注" :subtitle="id"
      :operation="note" memo="备注内容" @close="operation=''"/>
    <PaymentChange v-if="operation==='correct'" :receipt="ticket" @close="operation=''" @saved="changed"/>
    <ReturnForm v-if="operation==='return'" :receipt="ticket" @close="operation=''" @refund="follow" @exchange="exchange"/>
    <ServiceForm v-if="operation==='service'" :receipt="ticket" @close="operation=''" @saved="service"/>
  </template>
</template>
<style scoped>
.ribbon { background:var(--light); border-radius:8px }
</style>
