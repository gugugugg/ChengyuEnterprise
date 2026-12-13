<script setup lang="ts">
import { computed,ref } from 'vue'
import { ArrowLeftRight, CirclePlay, HandCoins, History, LogOut,RefreshCw } from 'lucide-vue-next'
import { type Shift,currency,today,shop,shift,refreshStatus,workstation } from '@/core/station'
import { storeQuery } from '@/core/catalog'
import { shiftColumns } from '@/core/shifts'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import { money,numeric,stamp,signedMoney } from '@/core/format'
import { showError } from '@/core/notices'
import DocRef from '@/shared/DocRef.vue'
import Download from '@/shared/Download.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import ShiftPanel from './ShiftPanel.vue'
import CashMove from './CashMove.vue'
import CashRoom from './CashRoom.vue'
import ShiftOpen from './ShiftOpen.vue'
import ShiftClose from './ShiftClose.vue'

const {read,consume}=useJump()
const selected=ref(read('id'))
const date=ref(read('date'))
const seller=ref('')
const action=ref('')
const office=computed(()=>workstation.role==='hq')
const feed=useList<Shift>('shifts',()=>({...storeQuery(),operator:seller.value,date:date.value}))
const turnover=computed(()=>shift.value?shift.value.sales-shift.value.refunds:0)
function refresh() {
  refreshStatus().catch(showError)
  feed.refresh()
}
function saved(r:Shift) {
  if (r.status==='closed') selected.value=r.id
  action.value=''
  feed.refresh()
}
function close() {
  selected.value=''
  if (read('id')) consume('id')
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>{{ office?'收银交班':'交接班' }}</h1><p>{{ shop.name }}　·　{{ today }}</p></div>
      <div class="actions">
        <button class="btn" v-if="office" @click="action='bags'"><HandCoins :size="16"/>现金室核对</button>
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>更新班次</button>
        <template v-if="shift">
          <button class="btn" @click="action='float'"><ArrowLeftRight :size="16"/>备用金存取</button>
          <button class="btn-primary" @click="action='close'"><LogOut :size="16"/>办理交班</button>
        </template>
        <button class="btn-primary" v-else @click="action='open'"><CirclePlay :size="16"/>开始营业</button>
      </div>
    </header>
    <section class="surface current" v-if="shift">
      <header>
        <div class="row-tight wrap">
          <span class="marker"/>在岗　<strong>{{ shift.operator }}</strong>
          <span class="gloss">自 {{ stamp(shift.opened_at) }}</span>
        </div>
        <button class="btn-link mono" @click="selected=shift.id">{{ shift.id }}　查看班报</button>
      </header>
      <dl class="ribbon">
        <div><dt>钱箱应有 · {{ currency }}</dt><dd>{{ money(shift.expected_cash,currency,true) }}</dd></div>
        <div><dt>开班备用金</dt><dd>{{ money(shift.opening,currency) }}</dd></div>
        <div><dt>交易笔数</dt><dd>{{ numeric(shift.tickets) }}</dd></div>
        <div><dt>退款额</dt><dd>{{ money(shift.refunds,currency) }}</dd></div>
        <div><dt>净销售额</dt><dd>{{ money(turnover,currency) }}</dd></div>
      </dl>
    </section>
    <section class="surface quiet row-between wrap" v-else>
      <div><h2>暂无营业中的班次</h2><p class="gloss">开班时请登记收银员和钱箱备用金。</p></div>
      <button class="btn" @click="action='open'">开班登记</button>
    </section>
    <section class="surface">
      <div class="tools">
        <h3 class="row-tight"><History :size="17"/>班次记录</h3>
        <label class="field-inline">开班日期<input type="date" v-model="date"></label>
        <label class="field-inline">收银员<input v-model.trim="seller" placeholder="姓名"></label>
        <button class="btn-link" @click="date=seller=''">清除</button>
        <span class="grow"/>
        <Download path="shifts" :query="feed.params.value" :file="'收银交班_'+shop.id+'_'+today" :columns="shiftColumns"/>
      </div>
      <RecordSet :source="feed" scroll label="暂无班次记录" v-slot="{items}">
        <table class="grid-table">
          <thead><tr>
            <th>班次 / 收银员</th><th>开班 / 交班</th><th class="num">笔数</th><th class="num">净销售额</th>
            <th class="num">应有现金</th><th class="num">实点</th><th class="num">长短款</th><th>状态</th><th class="stick">操作</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.id">
              <td><DocRef :code="r.id" label="班次编号"/><span class="aux">{{ r.operator }}</span></td>
              <td class="timestamp">{{ stamp(r.opened_at) }}<span class="aux">{{ stamp(r.closed_at) }}</span></td>
              <td class="num">{{ numeric(r.tickets) }}</td><td class="num weight">{{ money(r.sales-r.refunds,currency) }}</td>
              <td class="num">{{ money(r.expected_cash,currency) }}</td><td class="num">{{ money(r.actual_cash,currency) }}</td>
              <td class="num" :class="{negative:r.actual_cash!==null&&r.actual_cash!==r.expected_cash}">
                {{ r.actual_cash===null?'—':signedMoney(r.actual_cash-r.expected_cash,currency) }}
              </td>
              <td><StateTag :value="r.status"/></td>
              <td class="stick fit"><button class="btn-link">班报</button></td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <CashRoom v-if="action==='bags'" :initial="date" @close="action=''"/>
    <ShiftPanel v-if="selected" :id="selected" @close="close"/>
    <CashMove v-if="action==='float'" @close="action=''" @saved="saved"/>
    <ShiftOpen v-if="action==='open'" @close="action=''" @saved="saved"/>
    <ShiftClose v-if="action==='close'" @close="action=''" @saved="saved"/>
  </main>
</template>

<style scoped>
.quiet,.current header { padding:var(--space) }
.current header { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:9px; border-bottom:1px solid var(--line) }
.current .ribbon>div:first-child dd { color:var(--port) }
.marker { display:block; width:8px; height:8px; border-radius:50%; background:#24a47a; margin:0 5px; box-shadow:0 0 0 4px #dff4ec }
</style>
