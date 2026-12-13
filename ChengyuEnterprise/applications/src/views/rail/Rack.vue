<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus, Settings2 } from 'lucide-vue-next'
import { currency, today } from '@/core/station'
import { current, issue } from '@/core/district'
import { useList, useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { stamp, money } from '@/core/format'
import { faces, measures, motion, position, states, type Box, type Movement, type Strip } from '@/core/rail'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Modal from '@/shared/Modal.vue'
import Placard from './Placard.vue'
import Fitting from './Fitting.vue'

const props=defineProps<{code:string}>()
const emit=defineEmits<{
  change:[];settings:[Box];edit:[number[]];inspect:[number[]];open:[string];group:[string]
}>()
const path='rail/panels/'+props.code
const {data:box,loading,error,refresh}=useRead<Box>(path,current())
const {working,reason,perform}=useAction()
const mode=ref('cards')
const search=ref('')
const select=ref('active')
const chosen=ref<number[]>([])
const address=ref('')
const kind=ref('')
const dialog=ref('')
const picked=ref<Strip>()
const note=ref('')
const date=ref(today.value)
const amount=ref('' as string|number)
const replace=ref(false)
const events=useList<Movement>(path+'/events',current(()=>({
  address:address.value,kind:kind.value,
})),{enabled:()=>mode.value==='events'})
const list=computed(()=>(box.value?.items||[]).filter(r=>{
  if(select.value==='active'&&!r.active)return false
  if(select.value==='empty'&&(!r.active||r.image))return false
  if(select.value==='off'&&r.active)return false
  if(select.value==='low'&&(!r.low||!r.active))return false
  const terms=[r.name,r.sku,r.location,r.address,r.image?.sku,r.image?.title]
  return terms.join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
}))
const choices=computed(()=>list.value.filter(row=>row.active).map(row=>row.address))
const everything=computed(()=>choices.value.length>0&&choices.value.every(n=>chosen.value.includes(n)))
function mark(){
  const ids=new Set(chosen.value)
  const action=everything.value?'delete':'add'
  choices.value.forEach(id=>ids[action](id))
  chosen.value=[...ids]
}
function change(){
  dialog.value=''
  chosen.value=[]
  refresh()
  if(mode.value==='events')events.refresh()
  emit('change')
}
function install(row?:Strip){
  picked.value=row
  dialog.value='install'
}
function handle(action:string){
  if(action==='reset'||action==='follow'){
    reason.value=''
    note.value=''
    dialog.value=action
  } else if(action==='collect'){
    perform(async()=>{
      const out=await issue<{cycles:number;sent:number;held:number;failed:number}>(path+'/collect')
      notify('已处理 '+out.cycles+' 批','完成 '+out.sent+' 张，待领 '+out.held+' 张，未写入 '+out.failed+' 张')
      change()
    })
  }
}
function apply(){
  perform(async()=>{
    const renew=dialog.value==='follow'
    const out=await issue<Box&{installed?:number[]}>(path+'/'+dialog.value,renew?{
      date:date.value,limit:amount.value,replace:replace.value,
    }:{reason:note.value})
    notify(renew?'已接入 '+out.installed?.length+' 个签位':'控制盒已重启',out.name)
    change()
  },true)
}
function view(id:string){
  dialog.value=''
  emit('open',id)
}
defineExpose({refresh})
</script>

<template>
  <div class="bench">
    <AsyncState :loading="loading&&!box" :error="error" @retry="refresh">
      <template v-if="box">
        <div class="head">
          <div>
            <div class="row-tight">
              <h2>{{box.name}}</h2><span class="subtle">{{box.code}}　{{faces[box.face]}}</span>
              <button class="btn-icon" aria-label="调整控制盒" @click="emit('settings',box)"><Settings2 :size="17"/></button>
            </div>
            <p class="subtle">{{box.connected?'已接通':'已脱机'}} · 通道 {{box.channel}}
             　{{box.workers}} 路 × {{box.bundle}} 张　{{box.trace?'逐行校样':'整排写入'}}
             　{{box.signoff?'暂留回条':'直收'}}　字盘占用 {{box.busy}}</p>
          </div>
          <div class="actions">
            <button v-if="box.fixture" class="btn" @click="handle('follow')">按陈列接入</button>
            <button class="btn" @click="install()"><Plus :size="15"/>装夹条</button>
          </div>
        </div>
        <div class="tools">
          <nav class="switcher" aria-label="签位展示">
            <button v-for="(label,k) in {cards:'签面',rows:'签位表',events:'流转'}" :key="k"
              :aria-pressed="k===mode" @click="mode=k">{{label}}</button>
          </nav>
          <template v-if="mode!=='events'">
            <SearchInput v-model="search" placeholder="签位、货号或品名"/>
            <select v-model="select" aria-label="签位状态">
              <option value="active">在用 {{box.connected_labels}}</option>
              <option value="empty">空白 {{box.blank}}</option>
              <option value="low">低电量 {{box.battery_low}}</option>
              <option value="off">已摘下 {{box.total-box.connected_labels}}</option>
              <option value="all">全部 {{box.total}}</option>
            </select>
          </template>
          <template v-else>
            <input size="10" v-model.lazy.trim="address" placeholder="签位号" aria-label="签位号">
            <select v-model="kind" aria-label="操作">
              <option value="">全部操作</option>
              <option v-for="(label,k) in motion" :key="k" :value="k">{{label}}</option>
            </select>
          </template>
          <span class="grow"/>
          <button class="btn-link" @click="emit('group','orders')">编版簿</button>
          <button class="btn-link" @click="emit('group','walks')">巡签簿</button>
        </div>
        <div class="batch" v-if="mode!=='events'">
          <label class="row-tight"><input type="checkbox" :checked="everything" @change="mark">选本页在用签</label>
          <template v-if="chosen.length">
            <button class="btn-link" @click="emit('edit',chosen)">编版 {{chosen.length}} 张</button>
            <button class="btn-link" @click="emit('inspect',chosen)">巡选中签位</button>
            <button class="btn-link" @click="chosen=[]">清空</button>
          </template>
          <span class="grow"/>
          <button class="btn-link" :disabled="working||!box.replies_due" @click="handle('collect')">
            领取回条 {{box.replies_due}}
          </button>
          <button class="btn-link" @click="handle('reset')">重启</button>
        </div>
        <RecordSet v-if="mode==='events'" :source="events" label="暂无流转记录">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>时间</th><th>经办</th><th>操作</th><th>签位</th><th>凭单</th><th>说明</th></tr></thead>
              <tbody><tr v-for="e in items" :key="e.id">
                <td>{{stamp(e.stamp)}}</td><td>{{e.operator}}</td>
                <td>{{motion[e.kind]||states[e.kind]?.[0]||e.kind}}</td>
                <td>{{e.address?position(e.address):'—'}}</td><td>{{e.document||'—'}}</td><td>{{e.memo}}</td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
        <AsyncState v-else :empty="!list.length" label="没有对应的签位" hint="可按陈列顺序接入或逐个装夹条">
          <div v-if="mode==='cards'" class="fixtures">
            <article v-for="r in list" :key="r.address" :class="{selected:chosen.includes(r.address)}">
              <header>
                <label class="row-tight">
                  <input v-if="r.active" type="checkbox" v-model="chosen" :value="r.address">
                  {{r.location}}
                </label>
                <span :class="{warn:r.low}">{{r.voltage}}%</span>
              </header>
              <button @click="install(r)" :aria-label="'调阅签位 '+r.location">
                <Placard :screen="r.image" :mask="r.active?'':'已摘下'"/>
              </button>
              <p>{{r.sku}}　{{r.name}}</p>
            </article>
          </div>
          <div v-else class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>签位</th><th>绑定商品</th><th>实显</th><th>单位</th><th>电量</th>
                <th>最近下发</th><th/></tr></thead>
              <tbody><tr v-for="r in list" :key="r.address">
                <td><label class="row-tight">
                  <input v-if="r.active" v-model="chosen" type="checkbox" :value="r.address">{{r.location}}
                </label></td>
                <td>{{r.name}}<p class="subtle">{{r.sku}} · {{faces[r.face]}}</p></td>
                <td>{{r.active?(r.image?.title||'空白'):'已摘下'}}
                  <p class="subtle" v-if="r.image">{{money(r.image.price,currency,true)}} / {{measures[r.image.unit]}}</p></td>
                <td>{{measures[r.unit]}}</td><td :class="{warn:r.low}">{{r.voltage}}%</td>
                <td><button v-if="r.booklet" class="btn-link" @click="view(r.booklet)">{{r.booklet}}</button>
                  <p class="subtle">{{stamp(r.seen)}}</p></td>
                <td><button class="btn-link" @click="install(r)">调阅</button></td>
              </tr></tbody>
            </table>
          </div>
        </AsyncState>
        <Fitting v-if="dialog==='install'" :box="box" :slot="picked" @close="dialog=''" @save="change" @open="view"/>
        <Modal v-if="dialog==='follow'" title="按陈列顺序接入" :subtitle="box.name+' · '+box.fixture"
          submit="重新接入" :pending="working" :error="reason" @close="dialog=''" @submit="apply">
          <div class="form-grid">
            <label class="field"><span>陈列日</span><input v-model="date" type="date" required></label>
            <label class="field"><span>接入数量</span><input v-model="amount" type="number" min="1" placeholder="全部"></label>
            <label class="field-inline span-all">
              <input type="checkbox" v-model="replace">摘下未列入本次陈列的夹条
            </label>
            <p class="subtle span-all">从 {{position(box.cabinet*100+box.first)}} 起，逐个签位更新在架商品。</p>
          </div>
        </Modal>
        <Modal v-if="dialog==='reset'" title="重启控制盒" :subtitle="box.name" submit="确认重启"
          :pending="working" :error="reason" @close="dialog=''" @submit="apply">
          <div class="stack">
            <p>重新接通通道 {{box.channel}}，归还机房字盘。当前 {{box.replies_due}} 个回条待领。</p>
            <label class="field"><span>重启原因</span><input v-model.trim="note" required></label>
          </div>
        </Modal>
      </template>
    </AsyncState>
  </div>
</template>
<style scoped>
.bench { min-width:0 }
.head,.batch { display:flex;align-items:center;flex-wrap:wrap;gap:16px }
.head { justify-content:space-between;padding:16px 20px 0 }
.batch { padding:6px 20px 10px;color:var(--quiet);font-size:13px }
.switcher { display:flex;padding:3px;border-radius:6px;background:var(--page) }
.switcher button { padding:5px 10px;font-size:13px;border-radius:4px;color:var(--quiet) }
.switcher button[aria-pressed=true] { background:white;box-shadow:0 1px 3px #1b414424;color:var(--port);font-weight:650 }
.fixtures { display:grid;grid-template-columns:repeat(auto-fill,minmax(min(252px,100%),1fr));gap:14px;padding:10px 20px 24px }
article { padding:10px 12px;border-radius:8px;border:1px solid var(--rule);min-width:0;display:grid;gap:9px }
article.selected { background:var(--mist);border-color:var(--sea) }
article button { text-align:left;min-width:0;transition:transform .15s }
article button:hover { transform:translateY(-2px) }
article header { display:flex;align-items:center;justify-content:space-between;color:var(--quiet);font-size:13px }
article label { color:var(--ink);font:600 14px var(--font-ref) }
article p { overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text);font-size:12px }
.warn { color:var(--copper-dark) }
</style>
