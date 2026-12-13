<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Route,RefreshCw } from 'lucide-vue-next'
import { type Note,type Route as Trip,noteStates,runStates } from '@/core/delivery'
import { useList,useSelection } from '@/core/lists'
import { useJump } from '@/core/params'
import { depotId,depotStore,shopId,stores,storeName,workstation } from '@/core/station'
import { stamp,qty,money } from '@/core/format'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import DeliveryNote from './DeliveryNote.vue'
import RouteDraft from './RouteDraft.vue'
import Incidents from './Incidents.vue'
import TripPanel from './TripPanel.vue'

const {read,consume}=useJump()
const warehouse=workstation.role==='warehouse'
const choices=computed(()=>warehouse?stores.value.filter(x=>x.warehouse_id===depotId.value):stores.value)
const site=ref(read('store',warehouse?depotStore.value.id:shopId.value))
const mode=ref(read('tab','notes'))
const status=ref('')
const date=ref('')
const state=ref('')
const day=ref('')
const selectedNote=ref(read('note'))
const trip=ref(read('id'))
const plan=ref(false)
const {selection,selected,toggle,togglePage,clear}=useSelection<Note>()
const notes=useList<Note>('delivery/notes',()=>({
  store_id:site.value,promised:date.value,status:status.value,warehouse_id:warehouse?depotId.value:undefined,
}))
const runs=useList<Trip>('delivery/rounds',()=>({
  store_id:site.value,state:state.value,day:day.value,
}))
const assignable=(r:Note)=>!r.route_id&&['ready','waiting'].includes(r.status)
function scheduled(r:Trip) {
  clear()
  day.value=r.day
  state.value=runs.search.value=''
  runs.find()
  mode.value='routes'
  plan.value=false
  refresh()
  trip.value=r.id
}
function changed() {
  clear()
  notes.refresh()
}
function refresh() {
  notes.refresh()
  runs.refresh()
}
function close() {
  selectedNote.value=trip.value=''
  consume('id','note')
}
watch(site,clear)
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>同城配送</h1><p>{{ storeName(site) }}　·　配送单与车班调度</p></div>
      <div class="actions">
        <select v-model="site" aria-label="配送站"><option v-for="s in choices" :key="s.id" :value="s.id">{{ s.name }}</option></select>
        <button class="btn-icon" aria-label="刷新" @click="refresh"><RefreshCw :size="16"/></button>
        <button class="btn-primary" v-if="mode==='notes'" :disabled="!selected.length" @click="plan=true">
          <Route :size="16"/>编排路线{{ selected.length?' · '+selected.length:'' }}
        </button>
      </div>
    </header>
    <div class="tabs">
      <button :aria-pressed="mode==='notes'" @click="mode='notes'">配送单</button>
      <button :aria-pressed="mode==='routes'" @click="mode='routes'">车班与签收</button>
      <button :aria-pressed="mode==='incidents'" @click="mode='incidents'">配送异常</button>
    </div>
    <section class="surface" v-if="mode==='notes'">
      <div class="tools">
        <SearchInput v-model="notes.search.value" placeholder="运单号、地址、电话或收货人" @submit="notes.find"/>
        <label class="field-inline">预约日<input type="date" v-model="date"></label>
        <select v-model="status" aria-label="配送状态">
          <option value="">全部状态</option><option v-for="(s,key) in noteStates" :key :value="key">{{ s[0] }}</option>
        </select>
        <button class="btn-link" @click="date=status=notes.search.value='';notes.find()">清除筛选</button>
        <span class="grow"/>
        <button class="btn-link" v-if="selection.size" @click="clear">取消选择</button>
      </div>
      <RecordSet :source="notes" v-slot="{items}" scroll label="暂无配送单" hint="送货上门订单出库后进入本店调度队列">
        <table class="grid-table">
          <thead><tr>
            <th><input type="checkbox" aria-label="全选本页待配车" :disabled="!items.some(assignable)"
              :checked="items.some(assignable)&&items.filter(assignable).every(o=>selection.has(o.id))"
              @change="togglePage(items.filter(assignable))"></th>
            <th>配送单 / 运单号</th><th>收货人</th><th>地址 / 配送区</th><th>预约日 / 时段</th>
            <th class="num">箱 / 重量</th><th class="num">运费</th><th>状态</th><th class="stick">操作</th>
          </tr></thead>
          <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="selectedNote=r.id">
            <td @click.stop><input type="checkbox" :aria-label="'调度'+r.id" :disabled="!assignable(r)" :checked="selection.has(r.id)" @change="toggle(r)"></td>
            <td><DocRef :code="r.id"/><span class="aux">{{ r.tracking }}</span></td>
            <td>{{ r.recipient }}<span class="aux">{{ r.receiver_phone }}</span></td>
            <td><span class="main-item">{{ r.address }}</span><span class="aux">{{ r.area_name||'待核区域' }}</span></td>
            <td>{{ r.promised }}<span class="aux">{{ r.opens }}–{{ r.shuts }}</span></td>
            <td class="num">{{ r.crates }} 箱<span class="aux">{{ qty(r.weight_grams) }} kg</span></td>
            <td class="num">{{ money(r.fee,r.currency,true) }}</td><td><StateTag :value="r.status" :terms="noteStates"/></td>
            <td class="stick fit"><div class="row-buttons">
              <button class="btn-link">查看</button>
              <button class="btn-link" v-if="r.route_id" @click.stop="trip=r.route_id">车班</button>
            </div></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <section class="surface" v-if="mode==='routes'">
      <div class="tools">
        <SearchInput v-model="runs.search.value" placeholder="车次、车牌、驾驶员或清单号" @submit="runs.find"/>
        <label class="field-inline">发车日<input type="date" v-model="day"></label>
        <select v-model="state" aria-label="车班进度">
          <option value="">全部进度</option><option v-for="(s,key) in runStates" :key :value="key">{{ s[0] }}</option>
        </select>
        <button class="btn-link" @click="day=state=runs.search.value='';runs.find()">清除筛选</button>
      </div>
      <RecordSet :source="runs" v-slot="{items}" scroll label="暂无配送车班" hint="选择待配车的配送单后编排路线">
        <table class="grid-table">
          <thead><tr>
            <th>车班 / 清单号</th><th>车牌 / 驾驶员</th><th>计划出发 / 返回</th><th class="num">已送 / 站点</th>
            <th class="num">载重（kg）</th><th class="num">里程（km）</th><th>进度</th><th class="stick">操作</th>
          </tr></thead>
          <tbody><tr v-for="r in items" :key="r.id" class="clickable" @click="trip=r.id">
            <td><strong class="main-item">{{ r.name }}</strong><DocRef :code="r.manifest"/></td>
            <td>{{ r.plate }}<span class="aux">{{ r.driver_name }}</span></td>
            <td>{{ stamp(r.start_at) }}<span class="aux">{{ stamp(r.planned_end) }}</span></td>
            <td class="num">{{ r.delivered }} / {{ r.drops }}</td>
            <td class="num">{{ qty(r.load_grams) }}</td><td class="num">{{ qty(r.actual_meters??r.planned_meters) }}</td>
            <td><StateTag :terms="runStates" :value="r.state"/></td>
            <td class="stick fit"><button class="btn-link">作业与签收</button></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <Incidents v-if="mode==='incidents'" :key="site" :store="site" @trip="trip=$event" @changed="refresh"/>
    <DeliveryNote v-if="selectedNote" :id="selectedNote" :store="site" @close="close" @changed="changed"
      @trip="selectedNote='';trip=$event"/>
    <RouteDraft v-if="plan" :store="site" :notes="selected" @close="plan=false" @saved="scheduled"/>
    <TripPanel v-if="trip" :id="trip" :store="site" @close="close" @changed="refresh"/>
  </main>
</template>
