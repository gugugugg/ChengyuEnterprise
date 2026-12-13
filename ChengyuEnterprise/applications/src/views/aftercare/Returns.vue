<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlarmClock, ArrowUpRight, ClipboardList, Inbox, Plus, RefreshCw } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { stages, type Application, type Copy, type ReturnRow } from '@/core/aftercare'
import { shop, today, operator, online, storeShort, workstation } from '@/core/station'
import { money, stamp } from '@/core/format'
import { payments } from '@/core/labels'
import { useJump } from '@/core/params'
import { useAction, notify } from '@/core/notices'
import { useList } from '@/core/lists'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import Apply from './Apply.vue'
import ApplicationFile from './ApplicationFile.vue'
import RemittanceBook from './RemittanceBook.vue'
import Summary from './Summary.vue'

const jump=useJump()
const regional=workstation.role==='hq'
const source=ref(jump.read('ticket'))
const selected=ref(jump.read('id'))
const tab=ref(online.value?jump.read('tab',regional?'region':'received'):'local')
const waiting=ref(false)
const remote=ref(false)
const state=ref('')
const origin=ref('')
const receiver=ref('')
const from=ref('')
const through=ref('')
const creating=ref(!!source.value&&!selected.value)
const mailroom=ref<InstanceType<typeof RemittanceBook>>()
const totals=ref<InstanceType<typeof Summary>>()
const {working,perform}=useAction()
const choices=computed(()=>{
  const links=[['received','本店受理'],['origin','本店售出']]
  if (regional) links.unshift(['region','地区申请'],['assigned','转给我的'])
  links.push(['local','本地回执'],['mail','付款与递送'])
  if (regional) links.push(['report','办理汇总'])
  return links
})
const listing=computed(()=>!['local','mail','report'].includes(tab.value))
const requests=useList<ReturnRow>('agency/requests',current(()=>({
  role:tab.value,state:state.value,outlet:tab.value==='received'?'':receiver.value,
  sale_store:tab.value==='origin'?'':origin.value,operator:operator.value,
  from:from.value,to:through.value,waiting:waiting.value?1:undefined,remote:remote.value?1:undefined,
})),{enabled:listing})
const copies=useList<Copy>('agency/copies',current(()=>({
  status:state.value,original:origin.value,waiting:waiting.value?1:undefined,
})),{enabled:()=>tab.value==='local'})
watch(online,up=>{if (!up) tab.value='local'})
watch(tab,()=>{
  state.value=origin.value=receiver.value=''
  remote.value=waiting.value=false
})
function reload() {
  if (listing.value) return requests.refresh()
  if (tab.value==='local') return copies.refresh()
  if (tab.value==='mail') return mailroom.value?.reload()
  return totals.value?.reload()
}
function collect() {
  perform(async()=>{
    const result=await issue<{inspected:number;count:number}>('agency/receive')
    notify('本店回执已领','检查 '+result.inspected+' 份，有 '+result.count+' 份进度变化')
    await reload()
  })
}
function expire() {
  perform(async()=>{
    const result=await issue<{items:string[]}>('agency/expire')
    notify('到期清点完成',result.items.length+' 份申请已转到期')
    await reload()
  })
}
function open(id:string) {
  creating.value=false
  source.value=''
  selected.value=id
}
function close() {
  creating.value=false
  source.value=selected.value=''
  jump.consume('ticket','id')
}
function created(item:Application) {
  tab.value='received'
  requests.search.value=''
  requests.find()
  open(item.id)
  reload()
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div>
        <h1>{{regional?'退货审批':'异店退货'}}</h1>
        <p>{{storeShort(shop)}}　/　{{today}}　·　{{online?'联合售后':'凭本地回执办理'}}</p>
      </div>
      <div class="actions">
        <button class="btn" @click="reload" :disabled="working"><RefreshCw :size="15"/>刷新</button>
        <button v-if="regional" class="btn" @click="expire" :disabled="working||!online"><AlarmClock :size="16"/>清点到期</button>
        <button class="btn" :disabled="working||!online" @click="collect"><Inbox :size="16"/>批量领回执</button>
        <button class="btn-primary" :disabled="!online" @click="creating=true"><Plus :size="16"/>按原票受理</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button v-for="[k,title] of choices" :key="k" @click="tab=k"
          :aria-pressed="tab===k" :disabled="!online&&!['local','mail'].includes(k)">
          {{title}}
          <span class="tally" v-if="k===tab&&listing">{{requests.total.value}}</span>
        </button>
      </div>
      <template v-if="listing">
        <div class="tools">
          <SearchInput v-model="requests.search.value" placeholder="申请号、原票、顾客或退款号" @submit="requests.find"/>
          <select v-model="state" aria-label="申请进度">
            <option value="">全部进度</option>
            <option v-for="([name],k) in stages" :key="k" :value="k">{{name}}</option>
          </select>
          <ShopSelect v-if="tab!=='origin'" v-model="origin" label="原店" empty="全部原店"/>
          <ShopSelect v-if="tab!=='received'" v-model="receiver" label="受理店" empty="全部受理店"/>
          <label class="row-tight"><input type="checkbox" v-model="waiting">待审核</label>
          <label class="row-tight"><input type="checkbox" v-model="remote">只看异店</label>
          <div class="row-tight wrap">
            <input type="date" aria-label="受理起日" v-model="from">
            至 <input type="date" aria-label="受理止日" v-model="through">
          </div>
        </div>
        <RecordSet :source="requests" label="没有符合条件的退货申请" hint="异店退货可由受理店按顾客原票提交。">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr>
                <th>申请 / 原票</th><th>受理</th><th>顾客</th><th>进度</th>
                <th class="num">拟退金额</th><th>经办人</th><th>最近批复</th><th class="stick">办理</th>
              </tr></thead>
              <tbody>
                <tr v-for="row in items" :key="row.id">
                  <td>
                    <button class="stub-number" @click="open(row.id)">{{row.id}}</button>
                    <span class="aux mono">{{row.ticket}}</span>
                  </td>
                  <td class="nowrap">
                    {{shortName(row.outlet)}}<span class="aux">原店 · {{shortName(row.sale_store)}}</span>
                  </td>
                  <td class="nowrap">{{row.customer||'散客'}}<span class="aux">{{row.contact||row.member_id}}</span></td>
                  <td>
                    <StateTag :terms="stages" :value="row.state"/>
                    <span class="aux nowrap">{{stamp(row.created_at)}}</span>
                  </td>
                  <td class="num">
                    <strong>{{money(row.amount,row.currency,true)}}</strong>
                    <span class="aux">{{row.currency}} · {{payments[row.method]||row.method}}</span>
                  </td>
                  <td class="nowrap">{{row.assignee||row.reviewer||'待分配'}}<span class="aux">{{row.operator}} 提交</span></td>
                  <td><p class="clipped">{{row.comment_text||row.reason}}</p></td>
                  <td class="stick"><button class="btn btn-small" @click="open(row.id)">查看<ArrowUpRight :size="14"/></button></td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <template v-else-if="tab==='local'">
        <div class="tools">
          <SearchInput v-model="copies.search.value" placeholder="按申请、原票或顾客查询" @submit="copies.find"/>
          <ShopSelect v-model="origin" label="原店" empty="全部原店"/>
          <select v-model="state" aria-label="回执进度">
            <option value="">所有回执</option>
            <option v-for="([name],k) in stages" :key="k" :value="k">{{name}}</option>
          </select>
          <label class="row-tight"><input type="checkbox" v-model="waiting">仅未完结</label>
        </div>
        <RecordSet :source="copies" label="本店没有对应的回执" hint="联网后可以批量领取申请的最新进度。">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr>
                <th>申请号 / 原单号</th><th>销售店</th><th>回执状态</th><th class="num">核准额</th>
                <th>有效至</th><th>最近领取</th><th>付款记录</th><th class="stick">办理</th>
              </tr></thead>
              <tbody>
                <tr v-for="r in items" :key="r.id">
                  <td>
                    <button class="stub-number" @click="open(r.id)">{{r.id}}</button>
                    <span class="aux mono">{{r.ticket}}</span>
                  </td>
                  <td class="nowrap">{{shortName(r.original)}}<span class="aux">{{r.customer||'散客'}}</span></td>
                  <td><StateTag :terms="stages" :value="r.status"/></td>
                  <td class="num">{{money(r.amount,r.currency,true)}}</td>
                  <td class="nowrap">{{stamp(r.valid_through)}}</td>
                  <td class="nowrap">{{stamp(r.checked_at)}}<span class="aux">{{r.operator}}</span></td>
                  <td class="mono">{{r.refund_id||'—'}}<span v-if="r.refund_id" class="aux">{{r.transmitted?'已送达':'待递送'}}</span></td>
                  <td class="stick">
                    <button class="btn btn-small" @click="open(r.id)"><ClipboardList :size="14"/>回执</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <RemittanceBook v-else-if="tab==='mail'" ref="mailroom" @open="open"/>
      <Summary v-else ref="totals"/>
    </section>
    <Apply v-if="creating" :ticket="source" @close="close" @created="created" @open="open"/>
    <ApplicationFile v-if="selected" :code="selected" :key="selected" :local="tab==='local'||!online" :regional="regional"
      @close="close" @changed="reload" @origin="id=>{selected='';source=id;creating=true}"/>
  </section>
</template>

<style scoped>
.clipped {
  width: 16ch;
  overflow: hidden;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  font-size: 13px;
}
</style>
