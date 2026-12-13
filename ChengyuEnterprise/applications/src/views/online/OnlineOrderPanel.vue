<script setup lang="ts">
import { computed,ref } from 'vue'
import { PackageCheck,Printer,RefreshCw } from 'lucide-vue-next'
import { doc } from '@/core/rpc'
import { useRead } from '@/core/lists'
import {
  type OrderInfo,type OnlineCompare,phases,channelNames,stateOf,serviceModes,boxStates,timeText,
  marketplaces,nextStage,sections,replacement,printOrder,printParcel,moves,
} from '@/core/commerce'
import { storeName,warehouseName,shopId,chooseShop,workstation } from '@/core/station'
import { money,qty,stamp } from '@/core/format'
import { useAction } from '@/core/notices'
import { useJump } from '@/core/params'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'
import ProgressDialog from './ProgressDialog.vue'
import PackingDialog from './PackingDialog.vue'

const props=defineProps<{id:string;start?:string}>()
const emit=defineEmits<{changed:[];close:[];refund:[r:OrderInfo]}>()
const {move}=useJump()
const {perform,working}=useAction()
const {data:r,error,loading,refresh}=useRead<OrderInfo>(doc('web-orders',props.id))
const view=ref('products')
const action=ref(props.start||'')
const box=ref('')
const {data:check,error:diffError,loading:checking,refresh:recheck}=useRead<OnlineCompare>(
  doc('online/compare',props.id),()=>({store_id:r.value?.store_id}),()=>!!r.value&&view.value==='compare')
const step=computed(()=>r.value?nextStage(r.value):undefined)
const mutable=computed(()=>r.value&&!['cancelled','completed'].includes(r.value.status))
const pickup=computed(()=>r.value?.delivery==='pickup')
const tabs:Record<string,string>={products:'商品明细',boxes:'装箱单',payments:'收款记录',compare:'门店核对',history:'履约记录'}
const checks:Record<string,string>={status:'订单状态',revision:'单据版本',invoice:'开票',posted:'出库数量'}
const paidStates:Record<string,string>={accepted:'已收取',settled:'已结算',refunded:'已退回'}
function seal(id:string) {
  box.value=id
  action.value='seal'
}
async function saved(result?:OrderInfo) {
  const prior=action.value
  action.value=''
  if (result) r.value=result
  else await refresh()
  if (prior==='pick'||prior==='repack'||prior==='seal') view.value='boxes'
  if (prior==='pay') view.value='payments'
  if (prior==='ship'||prior==='complete') view.value='products'
  if (view.value==='compare') recheck()
  emit('changed')
}
function openTicket(entry:OrderInfo) {
  perform(async()=>{
    if (entry.store_id!==shopId.value) await chooseShop(entry.store_id)
    await move('/'+workstation.role+'/orders',{id:entry.id})
  })
}
</script>

<template>
  <Modal size="xl" drawer title="线上订单" :subtitle="id" @close="$emit('close')">
    <template #extra>
      <button class="btn-icon" aria-label="刷新订单" @click="refresh"><RefreshCw :size="17"/></button>
      <button class="btn btn-small" v-if="r" @click="printOrder(r)"><Printer :size="15"/>备货单</button>
    </template>
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <div class="row-tight wrap">
            <StateTag :value="r.status" :label="stateOf(r)" :terms="phases"/>
            <strong>{{ serviceModes[r.delivery] }}</strong>
            <span class="gloss">{{ storeName(r.store_id) }}　·　{{ warehouseName(r.warehouse_id) }}</span>
          </div>
          <span class="gloss">{{ marketplaces[r.channel]||r.channel }}　{{ stamp(r.created_at) }}</span>
        </div>
        <div class="shipping">
          <div class="stack-tight grow">
            <div class="row-tight wrap">
              <strong>{{ r.recipient }}</strong><span class="mono">{{ r.phone }}</span>
              <span v-if="r.member_id" class="tag">{{ r.member_id }}</span>
              <span class="tag orange" v-if="r.contactless">无接触投递</span>
            </div>
            <span v-if="pickup">自提点　{{ r.pickup?.point||r.location_code||'一楼服务台' }}　{{ r.pickup?.shelf }}</span>
            <span v-else>{{ r.district }}　{{ r.address }}　{{ r.postcode }}</span>
            <span v-if="r.slot">预约　{{ timeText(r.slot) }}</span>
            <span v-if="r.tracking">{{ r.carrier }}　<DocRef :code="r.tracking" label="运单号"/></span>
            <span v-if="r.pickup?.due_at&&r.status==='shipped'" class="gloss">请于 {{ stamp(r.pickup.due_at) }} 前提取</span>
            <span v-if="r.note" class="gloss">备注　{{ r.note }}</span>
          </div>
          <div class="stack-tight" v-if="mutable">
            <button class="btn-link" @click="action='modify'">修改信息</button>
            <button class="btn-link" v-if="pickup&&r.status==='shipped'" @click="action='point'">移动自提货位</button>
            <button class="btn-link" v-if="!pickup&&r.status!=='shipped'" @click="action='reschedule'">改约配送</button>
          </div>
        </div>
        <dl class="ribbon">
          <div><dt>商品金额 · {{ r.currency }}</dt><dd>{{ money(r.gross,r.currency) }}</dd></div>
          <div><dt>优惠</dt><dd>{{ money(r.discount,r.currency) }}</dd></div>
          <div><dt>运费</dt><dd>{{ money(r.shipping,r.currency) }}</dd></div>
          <div><dt>应收合计</dt><dd class="price">{{ money(r.net,r.currency,true) }}</dd></div>
          <div><dt>已收净额</dt><dd>{{ money(r.captured-r.refunded,r.currency) }}</dd></div>
        </dl>
        <div class="tabs">
          <button v-for="(label,key) in tabs" :key :aria-pressed="view===key" @click="view=key">{{ label }}</button>
        </div>
        <template v-if="view==='products'">
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr>
                <th>商品</th><th>温区 / 要求</th><th class="num">数量</th><th class="num">重量（kg）</th>
                <th class="num">单价</th><th class="num">优惠</th><th class="num">小计</th>
              </tr></thead>
              <tbody><tr v-for="line in r.lines" :key="line.position">
                <td><strong>{{ line.name }}</strong><span class="aux">{{ line.sku }}　{{ line.barcode }}</span></td>
                <td>{{ sections[line.storage]||line.storage }} · {{ replacement[line.substitute]||line.substitute }}
                  <span v-if="line.notes" class="aux">{{ line.notes }}</span>
                </td>
                <td class="num">{{ qty(line.qty_milli) }} {{ line.unit }}</td>
                <td class="num">{{ qty(line.weight_grams) }}</td><td class="num">{{ money(line.price,r.currency) }}</td>
                <td class="num">{{ money(line.discount,r.currency) }}</td><td class="num weight">{{ money(line.net,r.currency) }}</td>
              </tr></tbody>
            </table>
          </div>
          <div class="row-wide wrap" v-if="r.offers.length">
            <span v-for="(rule,i) in r.offers" :key="i" class="tag teal">{{ rule.name }}　{{ money(rule.amount,r.currency) }}</span>
          </div>
          <dl class="detail-grid three">
            <div><dt>预计重量</dt><dd>{{ qty(r.weight_grams) }} kg</dd></div>
            <div><dt>下单人</dt><dd>{{ r.operator }}</dd></div>
            <div><dt>收款期限</dt><dd>{{ stamp(r.deadline) }}</dd></div>
            <div><dt>外部单号</dt><dd><DocRef :code="r.external_id"/></dd></div>
            <div><dt>柜台参考号</dt><dd><DocRef :code="r.counter_ref"/></dd></div>
            <div><dt>交付时间</dt><dd>{{ stamp(r.completed_at) }}</dd></div>
          </dl>
        </template>
        <template v-if="view==='boxes'">
          <div class="row-between wrap" v-if="r.parcels.length">
            <h3>{{ r.parcels.length }} 箱 · {{ qty(r.weight_grams) }} kg</h3>
            <div class="actions">
              <button class="btn" v-if="r.status==='picking'" @click="action='repack'">重新装箱</button>
              <button class="btn" @click="printParcel(r,r.parcels)"><Printer :size="16"/>全部箱签</button>
            </div>
          </div>
          <p v-else class="empty-state">尚未生成箱签</p>
          <div class="surface" v-for="p in r.parcels" :key="p.id">
            <div class="tools">
              <strong>{{ p.parcel_no }} 号箱　{{ p.area }}</strong><DocRef :code="p.id" label="箱号"/>
              <StateTag :value="p.status" :terms="boxStates"/>
              <span class="grow"/>
              <button class="btn-link" v-if="p.status==='packed'" @click="seal(p.id)">{{ p.seal?'更换封签':'登记封签' }}</button>
              <button class="btn-link" @click="printParcel(r,[p])">打印箱签</button>
            </div>
            <div class="grid-wrap">
              <table class="grid-table">
                <tbody><tr v-for="c in p.contents" :key="c.position">
                  <td>{{ c.sku }}</td><td>{{ r.lines.find(i=>i.position===c.position)?.name }}</td>
                  <td class="num">{{ qty(c.qty_milli) }} {{ r.lines.find(i=>i.position===c.position)?.unit }}</td>
                  <td class="num">{{ qty(c.weight_grams) }} kg</td>
                </tr></tbody>
              </table>
            </div>
            <div class="box-end">{{ p.operator }}　{{ stamp(p.packed_at) }}　封签 {{ p.seal||'—' }}</div>
          </div>
        </template>
        <template v-if="view==='payments'">
          <div class="grid-wrap line" v-if="r.payments.length">
            <table class="grid-table">
              <thead><tr><th>支付流水</th><th>渠道</th><th>时间 / 经办</th><th>状态</th><th class="num">金额</th></tr></thead>
              <tbody><tr v-for="p in r.payments" :key="p.id">
                <td><DocRef :code="p.id"/><span class="aux">{{ p.reference }}</span></td>
                <td>{{ channelNames[p.method] }}</td><td>{{ stamp(p.created_at) }}<span class="aux">{{ p.operator }}</span></td>
                <td>{{ paidStates[p.state]||p.state }}<span class="aux">{{ p.batch_id }}</span></td>
                <td class="num weight">{{ money(p.amount,p.currency) }}</td>
              </tr></tbody>
            </table>
          </div>
          <p v-else class="empty-state">尚无收款流水</p>
        </template>
        <AsyncState v-if="view==='compare'" :loading="checking" :error="diffError" @retry="recheck">
          <template v-if="check">
            <div class="row-between wrap">
              <span :class="check.consistent?'tag green':'tag orange'">{{ check.consistent?'与门店一致':'有差异' }}</span>
              <span class="gloss">区域 {{ phases[check.central_status]?.[0] }}　·　门店 {{ phases[check.local_status]?.[0] }}</span>
              <button class="btn-link" @click="recheck">重新核对</button>
            </div>
            <div class="notch" v-for="(d,i) in check.differences" :key="i">
              {{ checks[d.field]||d.field }}　{{ d.sku }}　区域 {{ d.office }}　门店 {{ d.store||'—' }}
            </div>
            <div class="grid-wrap line">
              <table class="grid-table">
                <thead><tr>
                  <th>预留单号</th><th>货号</th><th class="num">预留</th><th class="num">出库</th><th class="num">释放</th><th>状态</th>
                </tr></thead>
                <tbody><tr v-for="item in check.reservations" :key="item.id">
                  <td><DocRef :code="item.id"/><span class="aux">{{ warehouseName(item.warehouse_id) }}</span></td>
                  <td>{{ item.sku }}</td><td class="num">{{ qty(item.qty_milli) }}</td><td class="num">{{ qty(item.used_milli) }}</td>
                  <td class="num">{{ qty(item.released_milli) }}</td><td><StateTag :value="item.status" :label="item.status==='held'?'预留中':undefined"/></td>
                </tr></tbody>
              </table>
            </div>
            <p v-if="check.invoice">销售小票　<DocRef :code="check.invoice"/></p>
          </template>
        </AsyncState>
        <ol class="timeline" v-if="view==='history'">
          <li v-for="e in r.events" :key="e.seq">
            <strong>{{ moves[e.action]||e.action }}</strong>　{{ e.operator }}
            <span class="gloss">　{{ stamp(e.created_at) }}</span>
            <p v-if="e.reason">{{ e.reason }}</p>
          </li>
        </ol>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn-link negative" v-if="r&&mutable&&r.status!=='shipped'" @click="action='cancel'">取消订单</button>
      <button v-if="r?.status==='completed'&&workstation.role!=='warehouse'" class="btn-link" @click="openTicket(r)" :disabled="working">
        {{ shopId===r.store_id?'查看销售小票':'切店查看小票' }}
      </button>
      <span class="grow"/>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button v-if="r?.status==='completed'&&r.refundable>0" class="btn-primary" @click="$emit('refund',r)">受理售后</button>
      <button v-if="step" class="btn-primary" @click="action=step.key"><PackageCheck :size="16"/>{{ step.name }}</button>
    </template>
  </Modal>
  <PackingDialog v-if="r&&['pick','repack'].includes(action)" :order="r" @close="action=''" @saved="saved"/>
  <ProgressDialog v-else-if="r&&action" :order="r" :action :parcel="box" @close="action=''" @saved="saved"/>
</template>

<style scoped>
.shipping { display:flex; gap:12px; padding-inline-start:15px; border-inline-start:3px solid var(--sea); align-items:center }
.ribbon { background:var(--light); border-radius:8px }
.box-end { padding:10px var(--space); font-size:12px; color:var(--subtle) }
</style>
