<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowUpRight, BookOpen, ChevronRight, MapPinned, Plus, RefreshCw } from 'lucide-vue-next'
import { books, bookName, current, shortName, stages } from '@/core/district'
import { routeNames, mandateStates, type Assignment, type Authority, type Network } from '@/core/agency'
import { online, shop, storeShort, today } from '@/core/station'
import { money, stamp } from '@/core/format'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import AuthorityFile from './AuthorityFile.vue'
import NewAuthority from './NewAuthority.vue'
import Enquiry from './Enquiry.vue'

const jump=useJump()
const run=ref(jump.read('run'))
const selected=ref(jump.read('id'))
const tab=ref(jump.read('tab',run.value||selected.value||!online.value?'file':'map'))
const opening=ref(!!run.value&&online.value&&!selected.value)
const date=ref(today.value)
const state=ref('')
const home=ref('')
const region=ref('')
const mode=ref('')
const local=ref(!online.value)
const choice=ref<Assignment>()
const {data:net,loading,error,refresh}=useRead<Network>('agency/network',
  current(()=>({on_date:date.value})),()=>tab.value==='map'&&!!online.value)
const papers=useList<Authority>('agency/mandates',current(()=>({
  state:state.value,home:home.value,run_id:run.value,local:local.value?1:undefined,
})),{enabled:()=>tab.value==='file'})
const visible=computed(()=>net.value?.items.filter(r=>
  (!region.value||region.value===r.region)
  && (!mode.value||Object.values(r.items).some(seat=>seat.route===mode.value))
)||[])
const shelf=ref<InstanceType<typeof Enquiry>>()
const request=ref({book:jump.read('book'),home:jump.read('home'),ref:jump.read('ref')})

watch(online,up=>{
  local.value=!up
  if (!up) tab.value='file'
})
function reload() {
  if (tab.value==='map') refresh()
  else if (tab.value==='file') papers.refresh()
  else shelf.value?.reload()
}
function created(item:Authority) {
  opening.value=false
  local.value=false
  tab.value='file'
  run.value=''
  state.value=''
  home.value=''
  papers.search.value=''
  papers.page.value=1
  selected.value=item.id
  papers.refresh()
}
function consult(seat:Assignment) {
  request.value={book:seat.book,home:seat.home,ref:''}
  choice.value=undefined
  tab.value='read'
}
function close() {
  selected.value=''
  jump.consume('id','run')
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>联合柜面</h1><p>{{storeShort(shop)}}　/　{{today}}　·　{{online?'地区业务承办':'门店留存联'}}</p></div>
      <div class="actions">
        <button class="btn" @click="reload"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="jump.move('/hq/handoff')"><BookOpen :size="16"/>营业交接</button>
        <button class="btn-primary" :disabled="!online" @click="opening=true"><Plus :size="16"/>拟主办通知</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="tab==='map'" :disabled="!online" @click="tab='map'"><MapPinned :size="15"/>网点分工</button>
        <button :aria-pressed="tab==='file'" @click="tab='file'">主办通知</button>
        <button :aria-pressed="tab==='read'" :disabled="!online" @click="tab='read'">调阅存根</button>
      </nav>
      <template v-if="tab==='map'">
        <div class="tools">
          <input type="date" v-model="date" aria-label="查询日期">
          <select v-model="region" aria-label="所属地区">
            <option value="">全部地区</option>
            <option value="CN">中国</option><option value="JP">日本</option><option value="US">美国</option>
          </select>
          <select v-model="mode" aria-label="办理方式">
            <option value="">全部方式</option>
            <option v-for="k of ['central','compare','branch']" :key="k" :value="k">{{routeNames[k][0]}}</option>
          </select>
          <button class="btn-link" @click="date=today;region='';mode=''">重置</button>
        </div>
        <AsyncState :loading="loading&&!net" :error="error" :empty="!visible.length" @retry="refresh">
          <div class="grid-wrap">
            <table class="grid-table assignments">
              <thead>
                <tr><th>营业网点</th>
                  <th v-for="b in books" :key="b.code"><div class="row-tight"><component :is="b.icon" :size="16"/>{{b.name}}</div></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in visible" :key="row.store_id">
                  <td class="nowrap">
                    <strong>{{shortName(row.store_id)}}</strong>
                    <span class="aux mono">{{row.store_id}} · {{row.warehouse}} · {{row.currency}}</span>
                  </td>
                  <td v-for="b in books" :key="b.code">
                    <button @click="choice=row.items[b.code]" :class="row.items[b.code].route"
                      :aria-label="[row.name,b.name,routeNames[row.items[b.code].route]?.[0]].join(' ')">
                      <span>
                        {{row.items[b.code].office || routeNames[row.items[b.code].route]?.[0]}}
                        <small v-if="row.items[b.code].office" class="aux">
                          {{row.items[b.code].clerk}} · {{routeNames[row.items[b.code].route]?.[0]}}
                        </small>
                      </span>
                      <ChevronRight :size="14"/>
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <footer class="paper-control" v-if="net">
            <span>显示 {{visible.length}} / {{net.branches}} 家门店</span>
            <span class="gloss">全网共 {{net.counts.central||0}} 席区域主办，{{net.counts.compare||0}} 席双栏试用</span>
          </footer>
        </AsyncState>
      </template>
      <template v-else-if="tab==='file'">
        <div class="tools">
          <SearchInput v-if="!local" v-model="papers.search.value" placeholder="通知号、标题或门店" @submit="papers.find"/>
          <ShopSelect v-if="!local" label="委托门店" empty="全部委托店" v-model="home"/>
          <select v-model="state" aria-label="通知进度">
            <option value="">全部进度</option>
            <option v-for="([name],code) in mandateStates" :key="code" :value="code">{{name}}</option>
          </select>
          <label class="row-tight"><input type="checkbox" v-model="local" :disabled="!online">只看本店留存</label>
          <button class="btn-link" v-if="run" @click="run=''">取消交接筛选 · {{run}}</button>
        </div>
        <RecordSet :source="papers" label="还没有主办通知" hint="从已开账的交接期拟一份通知，分配营业册和经办人。">
          <template #default="{items}">
            <table class="grid-table">
              <thead>
                <tr>
                  <th>通知</th><th>门店</th><th>生效期间</th><th>进度</th>
                  <th>{{local?'最近领用':'最近签批'}}</th><th>依据</th><th class="stick">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in items" :key="item.id">
                  <td>
                    <button class="btn-link" @click="selected=item.id">{{item.label}}</button>
                    <span class="aux mono">{{item.id}}</span>
                  </td>
                  <td>{{shortName(item.home)}}<span class="aux" v-if="item.seats">{{item.seats}} 个席位</span></td>
                  <td class="nowrap">{{item.effective}}<span class="aux">至 {{item.valid_until||'另行通知'}}</span></td>
                  <td><StateTag :terms="mandateStates" :value="item.state"/></td>
                  <td>{{local?stamp(item.checked_at):item.reviewed_by||'—'}}
                    <span class="aux" v-if="!local">{{item.review_note}}</span></td>
                  <td class="mono">{{item.run_id}}<span class="aux">{{item.comparison}}</span></td>
                  <td class="stick"><button class="btn btn-small" @click="selected=item.id">查看<ArrowUpRight :size="14"/></button></td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <Enquiry v-else ref="shelf" :initial="request" />
    </div>
    <Modal v-if="choice" :title="bookName(choice.book)+' · '+shortName(choice.home)" :subtitle="choice.on_date+' / '+choice.area"
        @close="choice=undefined">
      <div class="stack">
        <div class="attention-line">{{choice.basis}}</div>
        <dl class="slip-rows">
          <dt>实际承办</dt><dd><StateTag :terms="routeNames" :value="choice.route"/></dd>
          <dt>异地受理</dt><dd>{{choice.remote?'可受理':'向原店申请'}}</dd>
          <template v-if="choice.mandate">
            <dt>主办通知</dt><dd><button class="btn-link" @click="selected=choice.mandate;choice=undefined">{{choice.label}}</button></dd>
            <dt>授权店</dt><dd>{{shortName(choice.coordinator||choice.home)}}</dd>
            <dt>受托岗位</dt><dd>{{choice.office}} · {{choice.clerk}}</dd>
            <dt>业务期间</dt><dd>{{choice.effective}} 至 {{choice.valid_until||'另行通知'}}</dd>
            <dt>营业交接</dt><dd><StateTag :terms="stages" :value="choice.stage||''"/> {{choice.run_id}}</dd>
            <template v-if="choice.book==='sales'">
              <dt>自办金额</dt><dd>{{money(choice.allowance,choice.currency,true)}}</dd>
              <dt>回执有效期</dt><dd>{{choice.validity}} 天</dd>
            </template>
          </template>
        </dl>
      </div>
      <template #actions>
        <button v-if="choice.run_id" class="btn-primary" @click="consult(choice)">调阅营业存根</button>
      </template>
    </Modal>
    <NewAuthority v-if="opening" :run="run" @close="opening=false" @created="created" />
    <AuthorityFile v-if="selected" :code="selected" :local="local&&tab==='file'" @close="close" @changed="reload" />
  </section>
</template>

<style scoped>
.assignments td:not(:first-child) { padding: 5px 6px }
.assignments td:last-child { padding-right: var(--space) }
.assignments button {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  text-align: left;
  min-width: 145px;
  min-height: 54px;
  padding: 9px 13px;
  background: var(--light);
  color: var(--quiet);
  font-size: 13px;
  border-radius: var(--small);
}
.assignments button.central { background: var(--mist); color: var(--port-over) }
.assignments button.compare { color: #295986; background: #eff5fc }
.assignments button:hover { box-shadow: inset 0 0 0 1px var(--sea); color: var(--sea) }
.assignments small { font-size: 12px }
</style>
