<script setup lang="ts">
import { computed,ref } from 'vue'
import { BookUser, CreditCard, Filter, Gift, Plus, RefreshCw, Users } from 'lucide-vue-next'
import { useRead,useList,useSelection } from '@/core/lists'
import { useJump } from '@/core/params'
import { numeric,money,shortDate,percent } from '@/core/format'
import { storeQuery } from '@/core/catalog'
import { type Member,type MemberTotals,tierNames,memberStatus } from '@/core/club'
import { currency,shop,storeName,workstation } from '@/core/station'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import MemberEdit from './MemberEdit.vue'
import ProfilePanel from './ProfilePanel.vue'
import HouseholdDesk from './HouseholdDesk.vue'
import AwardShelf from './AwardShelf.vue'
import CardBook from './CardBook.vue'

const {read,consume}=useJump()
const office=computed(()=>workstation.role==='hq')
const selected=ref(read('id'))
const tab=ref(read('tab'))
const operation=ref('')
const local=ref(false)
const tier=ref('')
const state=ref('')
const advanced=ref(false)
const birthday=ref('')
const since=ref('')
const sort=ref('')
const points=ref(false)
const feed=useList<Member>('members',()=>({
  ...storeQuery(),local:local.value||undefined,tier:tier.value,status:state.value,
  birthday:birthday.value,joined_since:since.value,sort:sort.value,with_points:points.value||undefined,
}))
const totals=useRead<MemberTotals>('club/summary',storeQuery)
const summary=computed(()=>totals.data.value)
const chosen=useSelection<Member>()
const every=computed(()=>feed.items.value.every(r=>r.status!=='active'||chosen.selection.value.has(r.id)))
function refresh() {
  feed.refresh()
  totals.refresh()
}
function show(row:Member,view='identity') {
  operation.value=''
  selected.value=row.id
  tab.value=view
}
function close() {
  selected.value=tab.value=''
  if (read('id')||read('tab')) consume('id','tab')
}
function reset() {
  tier.value=state.value=birthday.value=since.value=sort.value=feed.search.value=''
  local.value=points.value=false
  feed.find()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>{{ office?'会员中心':'会员服务' }}</h1><p>{{ shop.name }}　·　本店本月会籍概况</p></div>
      <div class="actions">
        <button class="btn" v-if="office" @click="operation='cards'"><BookUser :size="16"/>卡表交换</button>
        <button class="btn" @click="operation='family'"><Users :size="16"/>家庭组</button>
        <button class="btn" @click="operation='awards'"><Gift :size="16"/>积分礼品</button>
        <button class="btn-primary" @click="operation='create'"><Plus :size="17"/>会员登记</button>
      </div>
    </header>
    <section class="surface">
      <dl class="ribbon">
        <div><dt>本店会籍</dt><dd>{{ numeric(summary?.customers) }}</dd></div>
        <div><dt>本月新增</dt><dd>{{ numeric(summary?.acquired) }}</dd></div>
        <div><dt>本月消费人数</dt><dd>{{ numeric(summary?.shoppers) }}</dd></div>
        <div><dt>会员消费占比</dt><dd>{{ percent(summary?.penetration_bp??null) }}</dd></div>
        <div><dt>储值余额 · {{ currency }}</dt><dd>{{ money(summary?.balance,currency) }}</dd></div>
      </dl>
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="会员姓名、编号、卡号或手机号" @submit="feed.find"/>
        <select v-model="tier" aria-label="会籍等级">
          <option value="">全部等级</option>
          <option v-for="level in tierNames" :key="level">{{ level }}</option>
        </select>
        <select v-model="state" aria-label="会籍状态">
          <option value="">全部状态</option>
          <option v-for="([label],key) in memberStatus" :key="key" :value="key">{{ label }}</option>
        </select>
        <label class="option"><input type="checkbox" v-model="local">仅本店登记</label>
        <button class="btn" @click="advanced=!advanced"><Filter :size="15"/>更多筛选</button>
        <button class="btn-link" @click="reset">清除</button>
        <button class="btn-icon push" @click="refresh" aria-label="刷新"><RefreshCw :size="16"/></button>
      </div>
      <div class="tools extra" v-if="advanced">
        <select v-model="birthday" aria-label="生日月份">
          <option value="">全部生日月份</option><option v-for="n in 12" :key="n" :value="n">{{ n }} 月生日</option>
        </select>
        <label class="field-inline">入会自<input v-model="since" type="date"></label>
        <select v-model="sort" aria-label="会员排序">
          <option value="">按会员编号</option>
          <option value="joined">最近入会</option>
          <option value="spend">累计消费降序</option>
          <option value="visits">到店次数降序</option>
          <option value="birthday">生日顺序</option>
        </select>
        <label class="option"><input v-model="points" type="checkbox">有可用积分</label>
      </div>
      <div class="tools selection" v-if="chosen.selected.value.length">
        <span>已选 {{ chosen.selected.value.length }} 位会员</span>
        <button class="btn-link" @click="operation='cards'"><CreditCard :size="16"/>导出卡表</button>
        <button class="btn-link push" @click="chosen.clear">取消选择</button>
      </div>
      <RecordSet :source="feed" scroll v-slot="{items}" label="没有符合条件的会员" hint="支持手机号、会员编号和实体卡号">
        <table class="grid-table">
          <thead>
            <tr>
              <th class="fit" v-if="office">
                <input type="checkbox" :checked="every" @change="chosen.togglePage(items.filter(x=>x.status==='active'))" aria-label="选择本页正常会籍">
              </th>
              <th>会员 / 编号</th><th>手机号</th><th>等级</th><th class="num">积分</th><th class="num">储值余额</th>
              <th>登记门店</th><th>会员状态</th><th class="stick">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in items" :key="row.id" class="clickable" :data-selected="chosen.selection.value.has(row.id)" @click="show(row)">
              <td v-if="office" @click.stop>
                <input type="checkbox" :disabled="row.status!=='active'" :aria-label="'选择'+row.id"
                  :checked="chosen.selection.value.has(row.id)" @change="chosen.toggle(row)">
              </td>
              <td><div class="name weight nowrap">{{ row.name }}</div><span class="aux"><DocRef :code="row.id" label="会员编号"/></span></td>
              <td class="mono">{{ row.phone }}</td>
              <td class="nowrap">{{ row.tier }}</td>
              <td class="num">{{ numeric(row.points) }}</td>
              <td class="num weight">{{ money(row.balance,row.currency) }}<span class="aux">{{ row.currency }}</span></td>
              <td class="nowrap">{{ storeName(row.store_id) }}<span class="aux">{{ shortDate(row.joined_at) }}</span></td>
              <td><StateTag :value="row.status" :terms="memberStatus"/></td>
              <td class="stick fit">
                <div class="row-buttons" @click.stop>
                  <button class="btn-link" @click="show(row)">档案</button>
                  <button v-if="row.status==='active'" class="btn-link" @click="show(row,'wallet')">储值</button>
                  <button v-if="row.status==='active'" class="btn-link" @click="show(row,'points')">积分</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <MemberEdit v-if="operation==='create'" @close="operation=''" @saved="show($event);refresh()"/>
    <HouseholdDesk v-if="operation==='family'" @close="operation=''" @changed="refresh"/>
    <AwardShelf v-if="operation==='awards'" @close="operation=''" @changed="refresh"/>
    <CardBook v-if="operation==='cards'" :members="chosen.selected.value" @close="operation=''" @saved="refresh"/>
    <ProfilePanel
      v-if="selected" :key="selected" :id="selected" :tab="tab" @close="close"
      @changed="refresh" @open="selected=$event;tab='identity'"
    />
  </main>
</template>

<style scoped>
.extra { padding-top:0 }
.selection { background:var(--mist); color:var(--port); font-size:13px }
</style>
