<script setup lang="ts">
import { computed,ref } from 'vue'
import { ArrowLeftRight, FilePlus2, RefreshCw } from 'lucide-vue-next'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { type Statement,calculation,statementColumns } from '@/core/forex'
import { stores,storeName,today } from '@/core/station'
import { money,stamp,units } from '@/core/format'
import Download from '@/shared/Download.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import SettlementPanel from './SettlementPanel.vue'
import DraftStatement from './DraftStatement.vue'
import RateLedger from './RateLedger.vue'
import Conversion from './Conversion.vue'

const {read,consume}=useJump()
const tab=ref(read('tab','statements'))
const month=ref(read('month',today.value.slice(0,7)))
const place=ref(read('store'))
const state=ref('')
const method=ref('')
const currency=ref('')
const outstanding=ref(false)
const selected=ref(read('id'))
const action=ref('')
const feed=useList<Statement>('settlements',()=>({
  group:!place.value,store_id:place.value,month:month.value,status:state.value,method:method.value,
  currency:currency.value,outstanding:outstanding.value||undefined,
}))
const inView=computed(()=>{
  const rows=feed.items.value
  const confirmed=rows.filter(r=>r.status==='confirmed')
  return {
    confirmed:confirmed.length,
    net:confirmed.reduce((sum,r)=>sum+r.cny_net,0),
    todo:rows.filter(r=>r.status==='draft').length,
    pending:rows.filter(r=>r.status!=='cancelled').reduce((sum,r)=>sum+r.pending,0),
  }
})
const rates=ref<InstanceType<typeof RateLedger>>()
function reset() {
  place.value=state.value=method.value=currency.value=''
  outstanding.value=false
  month.value=''
}
function close() {
  selected.value=''
  if (read('id')) consume('id')
}
function saved(data:Statement) {
  action.value=''
  reset()
  month.value=data.month
  selected.value=data.id
  feed.refresh()
}
function refresh() {
  if (tab.value==='rates') rates.value?.refresh()
  else feed.refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>集团结算</h1><p>门店本币收退　·　人民币合并报送</p></div>
      <div class="actions">
        <button class="btn-icon" title="刷新" @click="refresh"><RefreshCw :size="17"/></button>
        <button class="btn" @click="action='convert'"><ArrowLeftRight :size="16"/>汇兑试算</button>
        <button class="btn-primary" v-if="tab==='statements'" @click="action='new'"><FilePlus2 :size="16"/>编制月结单</button>
        <button class="btn-primary" v-if="tab==='rates'" @click="rates?.create()"><FilePlus2 :size="16"/>登记牌价</button>
      </div>
    </header>
    <div class="tabs">
      <button :aria-pressed="tab==='statements'" @click="tab='statements'">门店月结单</button>
      <button :aria-pressed="tab==='rates'" @click="tab='rates'">汇率簿</button>
    </div>
    <section class="surface" v-if="tab==='statements'">
      <div class="tools">
        <label class="field-inline">结算月<input type="month" v-model="month"></label>
        <select v-model="place" aria-label="机构筛选">
          <option value="">全部机构</option>
          <option v-for="s in stores" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
        <select v-model="currency" aria-label="原币">
          <option value="">全部币种</option><option v-for="(name,key) in units" :key :value="key">{{ name }}</option>
        </select>
        <select v-model="state" aria-label="确认状态">
          <option value="">全部状态</option><option value="draft">待确认</option>
          <option value="confirmed">已确认</option><option value="cancelled">已作废</option>
        </select>
        <select v-model="method" aria-label="折算方式">
          <option value="">全部方式</option>
          <option v-for="(name,key) in calculation" :key :value="key">{{ name }}</option>
        </select>
        <label class="row-tight"><input type="checkbox" v-model="outstanding">有未上传单据</label>
        <button class="btn-link" @click="reset">清除</button>
        <span class="grow"/>
        <Download path="settlements" :query="feed.params.value" :columns="statementColumns" :file="'门店月结单_'+(month||'全部')"/>
      </div>
      <dl class="ribbon rollup" v-if="feed.items.value.length">
        <div><dt>本页已确认</dt><dd>{{ inView.confirmed }} 份</dd></div>
        <div><dt>确认净额 · CNY</dt><dd class="price">{{ money(inView.net) }}</dd></div>
        <div><dt>待确认</dt><dd>{{ inView.todo }} 份</dd></div>
        <div><dt>待上传业务单</dt><dd>{{ inView.pending }} 张</dd></div>
      </dl>
      <RecordSet :source="feed" scroll>
        <template #empty>
          <h3>暂无月结单</h3>
          <p>按营业机构和账期编制，可先预览营业日明细。</p>
          <button class="btn" @click="action='new'">开始编制</button>
        </template>
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr>
              <th>营业机构 / 月结单</th><th>账期 / 截止日</th><th class="num">原币净额</th>
              <th class="num">汇率 / 方式</th><th class="num">折合人民币元</th><th>经办 / 计算时间</th>
              <th>状态</th><th class="stick">操作</th>
            </tr></thead>
            <tbody>
              <tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.id">
                <td><strong class="main-item">{{ storeName(r.store_id) }}</strong><DocRef :code="r.id"/></td>
                <td>{{ r.month }}<span class="aux">{{ r.cutoff }}</span></td>
                <td class="num">{{ money(r.net,r.currency) }}<span class="aux">{{ r.currency }}</span></td>
                <td class="num">{{ r.exchange_rate }}<span class="aux">{{ calculation[r.method] }}</span></td>
                <td class="num weight">{{ money(r.cny_net) }}</td>
                <td>{{ r.operator }}<span class="aux">{{ stamp(r.computed_at) }}</span></td>
                <td>
                  <StateTag :value="r.status" :label="r.status==='cancelled'?'已作废':undefined"/>
                  <span class="aux" v-if="r.pending&&r.status!=='cancelled'">待上传 {{ r.pending }} 张</span>
                </td>
                <td class="stick fit"><button class="btn-link">{{ r.status==='draft'?'核对':'查看' }}</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
    </section>
    <RateLedger ref="rates" v-if="tab==='rates'" @open="selected=$event"/>
    <DraftStatement v-if="action==='new'" :store="place" :month @saved="saved" @close="action=''"/>
    <SettlementPanel v-if="selected" :id="selected" @changed="feed.refresh" @close="close"/>
    <Conversion v-if="action==='convert'" @close="action=''"/>
  </main>
</template>

<style scoped>
.rollup { border-bottom:1px solid var(--line) }
</style>
