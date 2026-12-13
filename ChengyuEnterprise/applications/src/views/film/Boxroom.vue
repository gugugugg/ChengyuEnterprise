<script setup lang="ts">
import { computed, ref } from 'vue'
import { Archive, ClipboardCheck, FileSpreadsheet, Plus, RefreshCw, SquareArrowOutUpRight } from 'lucide-vue-next'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { useAction, notify } from '@/core/notices'
import { current, issue } from '@/core/district'
import { numeric, stamp } from '@/core/format'
import { bounds, download, films, type Box, type Cabinet, type Roll, type Ticket } from '@/core/film'
import { today, shop, storeShort } from '@/core/station'
import type { Page } from '@/core/rpc'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import BoxForm from './BoxForm.vue'
import BoxCount from './BoxCount.vue'
import Housing from './Housing.vue'

interface Keep extends Roll {box_label:string;disposition:string;pending:number;reading:number}
interface Retention extends Page<Keep>{summary:{disposition:string;items:number;leaves:number;originals:number}[]}
const terms:Record<string,string>={retained:'保管中',in_use:'在用',reserved:'加封',review:'到期复核',indefinite:'未定期'}
const jump=useJump()
const tab=ref('storage')
const code=ref(jump.read('box'))
const roll=ref(jump.read('roll'))
const creating=ref(!!jump.read('setup'))
const editing=ref(false)
const count=ref('')
const moving=ref(false)
const destination=ref('')
const selections=ref<string[]>([])
const showClosed=ref(false)
const overdue=ref(false)
const onlyOutstanding=ref(true)
const retained=ref('')
const date=ref(today.value)
const housing=ref<Roll>()
const picking=ref(false)
const toFile=ref('')
const selectedSlot=ref(0)
const close=ref(false)
const {working,reason,perform}=useAction()
const boxes=useList<Cabinet>('film-boxes',current(()=>({closed:showClosed.value?1:undefined})))
const {data:box,error,loading,refresh}=useRead<Box>(()=>code.value?'film-boxes/'+code.value:'',current())
const circulation=useList<Ticket>('film-leaves',current(()=>({
  overdue:overdue.value?1:undefined,outstanding:onlyOutstanding.value?1:undefined,
})),{enabled:()=>tab.value==='loans'})
const calendar=useList<Keep>('film-retention',current(()=>({
  date:date.value,disposition:retained.value,
})),{enabled:()=>tab.value==='dates'})
const summary=computed(()=>(calendar.data.value as Retention|undefined)?.summary||[])
const loose=useList<Roll>('films',current({state:'sealed'}),{size:150,enabled:()=>picking.value})
const destinations=useList<Cabinet>('film-boxes',current(),{enabled:()=>moving.value,size:200})
const toMove=computed(()=>box.value?.items.filter(r=>!r.ticket)||[])
function accept(b:Box) {
  editing.value=creating.value=false
  code.value=b.id
  if(roll.value) {
    picking.value=true
    toFile.value=roll.value
    selectedSlot.value=0
    roll.value=''
  }
  update()
}
function update() {
  boxes.refresh()
  refresh()
  if(tab.value==='loans')circulation.refresh()
  if(tab.value==='dates')calendar.refresh()
}
function inspect(id:string) {
  jump.move('/hq/films',{id})
}
function offer(slot:number) {
  selectedSlot.value=slot
  picking.value=true
  toFile.value=''
  reason.value=''
}
function insert() {
  perform(async()=>{
    const record=await issue<Roll>('films/'+toFile.value+'/file',{box:code.value,slot:selectedSlot.value||undefined})
    notify('卷袋已入柜',record.label+' · 第 '+record.box_slot+' 格')
    picking.value=false
    update()
  },true)
}
function transfer(memo:string) {
  perform(async()=>{
    const move=await issue<{items:unknown[]}>('film-boxes/'+code.value+'/transfer',{
      volumes:selections.value,destination:destination.value,memo,
    })
    notify(move.items.length+' 卷移交完毕')
    moving.value=false
    update()
  },true)
}
function retire() {
  perform(async()=>{
    await issue('film-boxes/'+code.value+'/close')
    close.value=false
    exit()
    update()
    notify('资料柜已停用')
  },true)
}
function exit() {
  code.value=''
  jump.consume('box','roll','setup')
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>资料柜</h1><p>{{storeShort(shop)}}　/　{{today}}　·　营业卷袋交接</p></div>
      <div class="actions">
        <button class="btn" @click="update"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="jump.move('/hq/films')"><Archive :size="16"/>营业卷</button>
        <button class="btn-primary" @click="creating=true"><Plus :size="16"/>登记资料柜</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="tab==='storage'" @click="tab='storage'">在册资料柜</button>
        <button :aria-pressed="tab==='loans'" @click="tab='loans'">借卷记录</button>
        <button :aria-pressed="tab==='dates'" @click="tab='dates'">保管期限</button>
      </nav>
      <template v-if="tab==='storage'">
        <div class="tools">
          <SearchInput v-model="boxes.search.value" placeholder="柜号、位置、保管员" @submit="boxes.find"/>
          <label class="row-tight"><input type="checkbox" v-model="showClosed">含停用</label>
        </div>
        <RecordSet :source="boxes" label="没有匹配的资料柜" hint="登记柜位与保管员后，可为封卷原件安排格位。">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>资料柜</th><th>位置</th><th>保管员</th><th>占用 / 总格</th><th>在柜</th><th>在借</th><th>最近实点</th><th class="stick">操作</th></tr></thead>
              <tbody>
                <tr v-for="c of items" :key="c.id">
                  <td><button class="btn-link" @click="code=c.id">{{c.title}}</button><span class="aux mono">{{c.id}}</span></td>
                  <td>{{c.location}}</td><td>{{c.custodian}}</td>
                  <td>
                    <span>{{c.assigned}} / {{c.current_limit}}</span>
                    <progress :value="c.assigned" :max="c.current_limit" aria-label="占用情况"/>
                  </td>
                  <td>{{c.in_stock}}</td><td>{{c.issued}}</td><td>{{stamp(c.counted_at)}}</td>
                  <td class="stick"><button class="btn-link" @click="code=c.id">{{c.closed_at?'已停用':'开柜'}}</button></td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <template v-else-if="tab==='loans'">
        <div class="tools">
          <label class="row-tight"><input type="checkbox" v-model="onlyOutstanding" :disabled="overdue">只看在借</label>
          <label class="row-tight"><input type="checkbox" v-model="overdue">仅逾期</label>
        </div>
        <RecordSet :source="circulation" label="暂无符合条件的外借记录">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>借据</th><th>营业卷</th><th>借卷人</th><th>用途</th><th>应还</th><th>验还</th><th class="stick">操作</th></tr></thead>
              <tbody>
                <tr v-for="r in items" :key="r.id">
                  <td class="mono">{{r.id}}<span class="aux">{{stamp(r.left_at)}}</span></td>
                  <td><button class="btn-link" @click="inspect(r.volume)">{{r.label}}</button><span class="aux">{{r.box_name}} · {{r.box_slot}} 格</span></td>
                  <td>{{r.borrower}}<span class="aux">{{r.receiving}}</span></td><td>{{r.purpose}}</td>
                  <td>{{r.due}}<span class="aux" v-if="r.days_due>0">逾期 {{r.days_due}} 天</span></td>
                  <td>{{stamp(r.returned)}}<span class="aux">{{r.condition}}</span></td>
                  <td class="stick">
                    <button class="btn-link" @click="inspect(r.volume)">查卷</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
      <template v-else>
        <div class="tools">
          <SearchInput v-model="calendar.search.value" placeholder="卷号或卷名" @submit="calendar.find"/>
          <label class="row-tight">复核日期<input type="date" v-model="date"></label>
          <select v-model="retained" aria-label="保管进度">
            <option value="">全部</option>
            <option v-for="(title,id) in terms" :key="id" :value="id">{{title}}</option>
          </select>
          <button class="btn-link" @click="date=today;retained='';calendar.search.value=''">重置</button>
        </div>
        <div class="paper-control" v-if="summary.length">
          <button class="btn-link" v-for="r in summary" :key="r.disposition" @click="retained=r.disposition">{{terms[r.disposition]}} {{r.items}} 卷 · {{numeric(r.originals)}} 份</button>
        </div>
        <RecordSet :source="calendar">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>卷名</th><th>营业期间</th><th>柜位</th><th>期限</th><th>进度</th><th>加封</th><th>调阅中</th><th class="stick">操作</th></tr></thead>
              <tbody>
                <tr v-for="r of items" :key="r.id">
                  <td><button class="btn-link" @click="inspect(r.id)">{{r.label}}</button><span class="aux mono">{{r.id}}</span></td>
                  <td>{{bounds(r.start_date,r.end_date)}}</td><td>{{r.box_label?r.box_label+' / '+r.box_slot:'—'}}</td>
                  <td>{{r.hold_until||'未注明'}}</td><td>{{terms[r.disposition]}}</td><td>{{r.pending}}</td><td>{{r.reading}}</td>
                  <td class="stick"><button class="btn-link" @click="housing=r">保管手续</button></td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </template>
    </div>
    <Modal v-if="code" :title="box?.title||'资料柜'" :subtitle="code" drawer size="xl" @close="exit">
      <AsyncState :loading="loading&&!box" :error="error" @retry="refresh">
        <div class="stack" v-if="box">
          <div class="row-between wrap">
            <h3>{{box.location}} · {{box.custodian}}</h3>
            <div class="actions">
              <button class="btn" @click="perform(()=>download('film-boxes/'+code+'/book','xlsx'))"><FileSpreadsheet :size="16"/>交接册</button>
              <button v-if="!box.closed_at" class="btn" @click="editing=true">调整</button>
              <button v-if="!box.closed_at" class="btn-primary" @click="count='new'"><ClipboardCheck :size="15"/>清点</button>
            </div>
          </div>
          <dl class="paper-band dark">
            <div><dt>在柜</dt><dd>{{box.in_stock}}<span>卷</span></dd></div>
            <div><dt>借出</dt><dd>{{box.issued}}<span>卷</span></dd></div>
            <div><dt>空位</dt><dd>{{box.available}}<span>/ {{box.current_limit}}</span></dd></div>
            <div><dt>原件</dt><dd>{{numeric(box.originals)}}<span>份</span></dd></div>
          </dl>
          <div class="cubbies" v-if="!box.closed_at">
            <template v-for="n in box.current_limit" :key="n">
              <button v-if="box.positions.includes(n)" class="vacant" @click="offer(n)" :aria-label="'放入第 '+n+' 格'">
                <span>{{String(n).padStart(2,'0')}}</span><Plus :size="16"/>
              </button>
              <button v-else :class="{away:box.items.find(r=>r.slot===n)?.ticket}" @click="housing=box?.items.find(r=>r.slot===n)">
                <span>{{String(n).padStart(2,'0')}}</span>
                <strong>{{box.items.find(r=>r.slot===n)?.label}}</strong>
              </button>
            </template>
          </div>
          <p v-if="box.notes" class="gloss">{{box.notes}}</p>
          <div class="surface" v-if="box.items.length">
            <div class="section-heading">
              <h3>卷袋清单</h3>
              <button class="btn-link" :disabled="!toMove.length" @click="moving=true;selections=toMove.map(o=>o.id);destination='';reason=''">
                <SquareArrowOutUpRight :size="15"/>移交其他柜
              </button>
            </div>
            <div class="grid-wrap">
              <table class="grid-table">
                <thead><tr><th>格</th><th>营业卷</th><th>期间</th><th>状态</th><th>借用情况</th><th>操作</th></tr></thead>
                <tbody>
                  <tr v-for="r of box.items" :key="r.id">
                    <td>{{r.slot}}</td><td><button class="btn-link" @click="inspect(r.id)">{{r.label}}</button><span class="aux mono">{{r.id}}</span></td>
                    <td>{{bounds(r.start_date,r.end_date)}}</td><td><StateTag :value="r.state" :terms="films"/></td>
                    <td>{{r.borrower||'—'}}<span class="aux">{{r.due}}</span></td>
                    <td><button class="btn-link" @click="housing=r">{{r.ticket?'验还':'保管手续'}}</button></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
          <div v-if="box.checks.length" class="surface">
            <h3 class="section-heading">实点记录</h3>
            <div class="body-line" v-for="r in box.checks" :key="r.id">
              <button class="stub-number" @click="count=r.id">{{r.id}}</button>
              <span>{{stamp(r.carried_out)}} · {{r.clerk}}</span>
              <span>实点 {{r.counted}}　外借 {{r.issued}}　需查 {{r.extra+r.missing+r.misplaced}}</span>
            </div>
          </div>
          <div class="row-between">
            <button v-if="!box.assigned&&!box.closed_at" class="btn-link" @click="close=true;reason=''">停用此柜</button>
            <span class="gloss">{{box.closed_at?'停用于 '+stamp(box.closed_at):'选择空位放入已封卷的营业资料。'}}</span>
          </div>
          <BoxCount v-if="count" :box="box" :previous="count==='new'?'':count" @refresh="update" @close="count=''"/>
          <BoxForm v-if="editing" :original="box" @close="editing=false" @done="accept"/>
          <OfficeNote v-if="moving" title="卷袋移交" :subtitle="box.title" :pending="working" :error="reason" @save="transfer" @close="moving=false">
            <label class="field"><span>接收柜</span><select v-model="destination" required>
              <option value="">选择资料柜</option>
              <option v-for="r in destinations.items.value.filter(c=>c.id!==code)" :key="r.id" :value="r.id">{{r.title}} · 可用 {{r.available}} 格</option>
            </select></label>
            <label class="row-tight" v-for="r in toMove" :key="r.id">
              <input type="checkbox" :value="r.id" v-model="selections">{{r.slot}} 格　{{r.label}}
            </label>
          </OfficeNote>
          <Modal v-if="picking" :title="selectedSlot?'放入第 '+selectedSlot+' 格':'放入首个空格'" :subtitle="box.title"
              :error="reason" :pending="working" submit="入柜" :disabled="!toFile" @submit="insert" @close="picking=false">
            <div class="stack">
              <SearchInput v-model="loose.search.value" placeholder="搜索未入柜的营业卷" @submit="loose.find"/>
              <AsyncState :loading="loose.loading.value" :error="loose.error.value" :empty="!loose.items.value.length"
                label="没有可入柜的营业卷" hint="封卷后再来选择位置。" @retry="loose.refresh">
                <label v-for="r in loose.items.value" class="row-tight" :key="r.id">
                  <input type="radio" v-model="toFile" :value="r.id">
                  <span>{{r.label}}<span class="aux mono">{{r.id}} · {{r.originals}} 份</span></span>
                </label>
              </AsyncState>
            </div>
          </Modal>
          <Modal v-if="close" title="停用资料柜" :subtitle="box.title" size="sm" submit="停用" danger :pending="working" :error="reason"
            @submit="retire" @close="close=false">停用后保留交接记录，不再安排新卷。</Modal>
        </div>
      </AsyncState>
    </Modal>
    <BoxForm v-if="creating" @done="accept" @close="creating=false"/>
    <Housing v-if="housing" :film="housing" @close="housing=undefined" @refresh="update"/>
  </section>
</template>

<style scoped>
progress { display:block; height:6px; width:110px; margin-top:5px; accent-color:var(--sea) }
.cubbies { display:grid; grid-template-columns:repeat(auto-fit,minmax(135px,1fr)); gap:1px; background:var(--line); border:1px solid var(--line); border-radius:6px; overflow:hidden }
.cubbies button { background:var(--mist); color:var(--port); display:flex; gap:10px; text-align:left; align-items:center; min-height:66px; padding:10px; min-width:0; border-radius:0 }
.cubbies button span { font:15px var(--font-ref); align-self:start }
.cubbies button strong { font-size:13px; line-height:1.45; overflow-wrap:anywhere }
.cubbies .vacant { background:var(--light); color:var(--quiet); justify-content:space-between }
.cubbies .away { background:var(--peach); color:var(--copper-dark) }
.cubbies button:hover { background:var(--foam); box-shadow:inset 0 0 0 1px var(--sea) }
</style>
