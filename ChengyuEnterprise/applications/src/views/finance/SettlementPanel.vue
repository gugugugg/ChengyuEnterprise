<script setup lang="ts">
import { computed,ref } from 'vue'
import { Printer, RefreshCw, CheckCheck } from 'lucide-vue-next'
import { doc,get,post } from '@/core/rpc'
import { useList,useRead } from '@/core/lists'
import { type StatementDetail,type SettlementReceipt,type LiveComparison,activity,fields,comparisonAmount } from '@/core/forex'
import { money,stamp,signedMoney } from '@/core/format'
import { chooseShop,shopId,operator } from '@/core/station'
import { useJump } from '@/core/params'
import { notify,useAction } from '@/core/notices'
import { printSheets } from '@/core/paper'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import DraftStatement from './DraftStatement.vue'
import StatementAmounts from './StatementAmounts.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const {move}=useJump()
const tab=ref('amounts')
const day=ref('')
const type=ref('')
const cashier=ref('')
const action=ref('')
const {working,perform}=useAction()
const path=doc('settlements',props.id)
const {data:r,loading,error,refresh}=useRead<StatementDetail>(path)
const store=computed(()=>r.value?.store_id)
const {data:comparison,loading:checking,error:liveError,refresh:recheck}=useRead<LiveComparison>(
  path+'/compare',()=>({store_id:store.value}),()=>!!store.value&&tab.value==='compare')
const register=useList<SettlementReceipt>(path+'/register',()=>({
  store_id:store.value,day:day.value,kind:type.value,operator:cashier.value,
}),{size:10,enabled:()=>!!store.value&&tab.value==='register'})
function inspect(date:string) {
  day.value=date
  cashier.value=''
  type.value=''
  tab.value='register'
}
function saved(result:StatementDetail) {
  r.value=result
  action.value=''
  tab.value='amounts'
  emit('changed')
}
function openTicket(receipt:SettlementReceipt) {
  perform(async()=>{
    if (store.value&&store.value!==shopId.value) await chooseShop(store.value)
    await move('/hq/orders',{id:receipt.original})
  })
}
function print() {
  perform(async()=>{
    const paper=await get<{id:string;text:string}>(path+'/print',{store_id:store.value})
    printSheets({title:'门店月结单',receipt:paper.text})
  })
}
async function update(note:string) {
  const kind=action.value
  const result=await post<StatementDetail>(path+'/'+kind,{
    store_id:store.value,operator:operator.value,reason:note,exception:kind==='confirm'?note:undefined,
  })
  notify(kind==='confirm'?'已确认结算':kind==='cancel'?'结算单已作废':'已重开结算单',result.id)
  saved(result)
}
const heading=computed(()=>action.value==='confirm'?'确认结算':action.value==='cancel'?'作废月结单':'重开月结单')
const opinion=computed(()=>action.value==='confirm'?(r.value?.differences.length?'差异处理意见':undefined):'处理原因')
</script>

<template>
  <Modal title="门店月结单" :subtitle="id" size="xl" drawer @close="$emit('close')">
    <template #extra>
      <button class="btn-icon" title="打印月结单" :disabled="working||!r" @click="print"><Printer :size="17"/></button>
    </template>
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="r.status"/>
            <span v-if="r.exported" class="tag teal">已传送</span>
            <span class="gloss">第 {{ r.revision }} 版　·　{{ stamp(r.computed_at) }} 更新</span>
          </div>
          <span v-if="r.confirmed_at">确认人 {{ r.confirmed_by }}　{{ stamp(r.confirmed_at) }}</span>
          <span class="gloss" v-else>编制人 {{ r.operator }}</span>
        </div>
        <div class="tabs">
          <button :aria-pressed="tab==='amounts'" @click="tab='amounts'">单据明细</button>
          <button :aria-pressed="tab==='register'" @click="inspect('')">收退流水</button>
          <button :aria-pressed="tab==='compare'" @click="tab='compare'">与当前账面核对</button>
          <button :aria-pressed="tab==='history'" @click="tab='history'">处理记录</button>
        </div>
        <template v-if="tab==='amounts'">
          <div v-if="r.differences.length" class="notch stack-tight">
            <div v-for="d in r.differences" :key="d.item" class="row-between">
              <strong>{{ d.item }}</strong>
              <span>{{ d.item.includes('单')?d.variance+' 张':signedMoney(d.variance,r.currency) }}</span>
            </div>
          </div>
          <StatementAmounts :data="r" @day="inspect"/>
          <p class="gloss" v-if="r.note">{{ r.note }}</p>
        </template>
        <template v-if="tab==='register'">
          <div class="actions">
            <label class="field-inline">营业日<input type="date" v-model="day" :min="r.month+'-01'" :max="r.cutoff"></label>
            <select aria-label="单据类型" v-model="type">
              <option value="">全部单据</option><option value="sale">销售</option><option value="refund">退款</option>
            </select>
            <label class="field-inline">收银员<input v-model.trim="cashier"></label>
            <button class="btn-link" @click="inspect('')">清除</button>
          </div>
          <RecordSet :source="register" v-slot="{items}" compact label="未找到对应收银记录">
            <table class="grid-table">
              <thead><tr>
                <th>单号</th><th>营业日</th><th>收银员</th><th class="num">原币金额</th><th class="num">税额</th>
                <th class="num">期间折合</th><th class="stick fit">操作</th>
              </tr></thead>
              <tbody><tr v-for="entry in items" :key="entry.id">
                <td><DocRef :code="entry.id"/><span class="aux">{{ entry.kind==='sale'?'销售':'退款' }}</span></td>
                <td>{{ entry.day }}</td><td>{{ entry.operator }}</td><td class="num">{{ money(entry.net,entry.currency) }}</td>
                <td class="num">{{ money(entry.tax,entry.currency) }}</td><td class="num">{{ money(entry.base_net) }}</td>
                <td class="stick fit">
                  <button class="btn-link" :disabled="working" @click="openTicket(entry)">{{ store===shopId?'原小票':'切店查看原单' }}</button>
                </td>
              </tr></tbody>
            </table>
          </RecordSet>
          <p class="gloss">期间折合按 {{ r.exchange_rate }} 计算，包含截止日前已补记的收退单据。</p>
        </template>
        <AsyncState v-if="tab==='compare'" :loading="checking" :error="liveError" @retry="recheck">
          <template v-if="comparison">
            <div class="row-between wrap">
              <h3>{{ comparison.equal?'未发现账面变动':comparison.changes.length+' 处变动' }}</h3>
              <button class="btn btn-small" @click="recheck"><RefreshCw :size="15"/>重新核对</button>
            </div>
            <p class="gloss">对照编制时 {{ stamp(comparison.stored) }} 和当前 {{ stamp(comparison.now) }} 的账面记录，使用同一截止日。</p>
            <div v-if="!comparison.equal" class="grid-wrap line">
              <table class="grid-table">
                <thead><tr><th>项目</th><th class="num">单据金额或取值</th><th class="num">当前金额或取值</th></tr></thead>
                <tbody><tr v-for="(change,i) in comparison.changes" :key="i">
                  <td>{{ change.day || fields[change.field!] || change.field }}
                    <span v-if="change.day" class="aux">当日净额 / 折合</span>
                  </td>
                  <td class="num">{{ comparisonAmount(change.original,change.field,r.currency) }}</td>
                  <td class="num weight">{{ comparisonAmount(change.live,change.field,r.currency) }}</td>
                </tr></tbody>
              </table>
            </div>
          </template>
        </AsyncState>
        <ol class="timeline" v-if="tab==='history'">
          <li v-for="step in r.history" :key="step.seq">
            <strong>{{ activity[step.action]||step.action }}</strong>
            <span class="gloss">　{{ step.operator }}　{{ stamp(step.moment) }}</span>
            <p v-if="step.memo">{{ step.memo }}</p>
          </li>
        </ol>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r?.status==='draft'">
        <button class="btn-link negative" @click="action='cancel'">作废</button>
        <span class="grow"/>
        <button class="btn" @click="action='recalculate'">重新计算</button>
        <button class="btn-primary" @click="action='confirm'"><CheckCheck :size="16"/>确认结算</button>
      </template>
      <template v-else>
        <button class="btn-link" v-if="r?.status==='confirmed'&&!r.exported" @click="action='reopen'">重开月结单</button>
        <span class="grow"/>
        <button class="btn" @click="$emit('close')">关闭</button>
        <button class="btn-primary" v-if="r" :disabled="working" @click="print"><Printer :size="16"/>打印单据</button>
      </template>
    </template>
  </Modal>
  <DraftStatement v-if="r&&action==='recalculate'" :original="r" @saved="saved" @close="action=''"/>
  <Ask v-else-if="r&&action" :title="heading" :submit="heading" :subtitle="r.id"
    :danger="action!=='confirm'" :operation="update" :memo="opinion" @close="action=''">
    <div class="row-between"><span>原币净额 · {{ r.currency }}</span><strong>{{ money(r.net,r.currency) }}</strong></div>
    <div class="row-between"><span>折合人民币元</span><strong class="price">{{ money(r.cny_net) }}</strong></div>
    <p v-if="action==='confirm'&&opinion" class="warning">存在未清差异，请注明核对结果。</p>
  </Ask>
</template>
