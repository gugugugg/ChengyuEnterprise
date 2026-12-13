<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Box, CheckCheck, Download, FileSpreadsheet, Printer, Send, Stamp } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { useJump } from '@/core/params'
import { bounds, directions, download, films, models, purposes, registerStates, sizes, usage, type Film } from '@/core/film'
import { issue, current, shortName } from '@/core/district'
import { money, numeric, qty, stamp } from '@/core/format'
import { online } from '@/core/station'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import Contents from './Contents.vue'
import Plates from './Plates.vue'
import Slip from './Slip.vue'
import Inspection from './Inspection.vue'
import Press from './Press.vue'
import Housing from './Housing.vue'

const props=defineProps<{id:string;view?:string}>()
const emit=defineEmits<{close:[];refresh:[]}>()
const jump=useJump()
const path='films/'+props.id
const {data:volume,loading,error,refresh}=useRead<Film>(path,current())
const {working,reason,perform}=useAction()
const tab=ref(props.view||'cover')
const doc=ref(0)
const page=ref(0)
const duplicates=ref<number[]>()
const housing=ref(false)
const action=ref('')
const until=ref('')
const labels:Record<string,string>={
  rescan:'重新取件',prepare:'缩印成卷',seal:'封卷',withdraw:'撤卷',publish:'送总目',
  receive:'领取批复',location:'送位置更正',
}
const prepared=computed(()=>!!volume.value?.leaves)
const sealed=computed(()=>['sealed','shelved','out'].includes(volume.value?.state||''))
const catalogue=computed(()=>volume.value?.catalogue?.summary)
const actions=computed(()=>{
  if (volume.value?.state==='selected') return ['withdraw','rescan','prepare']
  if (volume.value?.state==='prepared') return ['withdraw','rescan','seal']
  if (sealed.value&&online.value) return catalogue.value?['publish','location','receive']:['publish']
  return []
})
watch(volume,v=>{until.value=v?.hold_until||''})
async function update() {
  await refresh()
  emit('refresh')
}
function go(n:number) {
  doc.value=0
  page.value=n
  tab.value='pages'
}
function press(nums:number[]=[]){
  duplicates.value=nums
}
function getFile(kind:string) {
  perform(()=>download(path+'/'+kind,kind==='book'?'xlsx':undefined))
}
function save(name:string,text?:string) {
  perform(async()=>{
    await issue(path+'/'+name,{memo:text,hold_until:name==='seal'&&until.value?until.value:undefined})
    notify(labels[name]+'已办妥',volume.value?.label)
    action.value=''
    await update()
    tab.value='cover'
  },true)
}
function handle(name:string) {
  reason.value=''
  if(['prepare','receive','location'].includes(name))save(name)
  else action.value=name
}
</script>

<template>
  <Modal size="xl" drawer :title="volume?.label||'营业卷'" :subtitle="id" :pending="working" :error="action?'':reason" @close="emit('close')">
    <template #extra v-if="volume&&prepared">
      <button class="btn-icon" aria-label="下载交接册" title="交接册" @click="getFile('book')"><FileSpreadsheet :size="17"/></button>
      <button class="btn-icon" aria-label="下载机读卷" title="机读卷" @click="getFile('media')"><Download :size="17"/></button>
    </template>
    <AsyncState :loading="loading&&!volume" :error="error" @retry="refresh">
      <div class="stack" v-if="volume">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :terms="films" :value="volume.state"/>
            <strong>{{shortName(volume.branch)}}</strong>
            <span class="gloss">{{bounds(volume.start_date,volume.end_date)}}</span>
          </div>
          <div class="actions">
            <button v-if="prepared" class="btn btn-small" @click="press()"><Printer :size="15"/>复印室</button>
            <button v-if="sealed" class="btn btn-small" @click="housing=true"><Box :size="15"/>移交保管</button>
          </div>
        </div>
        <nav class="tabs">
          <button :aria-pressed="tab==='cover'" @click="tab='cover'">卷首</button>
          <button :aria-pressed="tab==='contents'" @click="tab='contents'">件目</button>
          <button v-if="prepared" :aria-pressed="tab==='pages'" @click="page=0;tab='pages'">底片</button>
          <button v-if="prepared" :aria-pressed="tab==='inspect'" @click="tab='inspect'">复阅</button>
          <button :aria-pressed="tab==='events'" @click="tab='events'">流转</button>
        </nav>
        <template v-if="tab==='cover'">
          <dl class="paper-band dark">
            <div><dt>原件</dt><dd>{{numeric(volume.originals)}}<span>份</span></dd></div>
            <div><dt>底片</dt><dd>{{prepared?numeric(volume.leaves):'—'}}<span>页</span></dd></div>
            <div><dt>营业额 · {{volume.currency}}</dt><dd>{{prepared?money(volume.net,volume.currency):'—'}}</dd></div>
            <div><dt>含税额</dt><dd>{{prepared?money(volume.tax,volume.currency):'—'}}</dd></div>
          </dl>
          <div class="split-fields">
            <dl class="slip-rows">
              <dt>归档</dt><dd>{{volume.section||'—'}}　{{purposes[volume.purpose]}}</dd>
              <dt>式样</dt><dd>{{models[volume.template]}}　JB {{volume.edition}}</dd>
              <dt>字库</dt><dd>{{volume.encoding.toUpperCase()}} · {{volume.format.columns}} 栏 × {{volume.line_width}} 字位</dd>
              <dt>制卷</dt><dd>{{volume.creator}}　{{stamp(volume.created)}}</dd>
              <dt>正文</dt><dd>{{prepared?sizes(volume.payload_bytes)+' · '+volume.frames+' 段':'尚未缩印'}}</dd>
            </dl>
            <dl class="slip-rows">
              <dt>封卷</dt><dd>{{stamp(volume.sealed)}}</dd>
              <dt>保管</dt><dd>{{volume.keeper||'—'}}</dd>
              <dt>保管期末</dt><dd>{{volume.hold_until||'未指定'}}</dd>
              <dt>柜格</dt>
              <dd>
                <button class="stub-number" v-if="volume.box" @click="jump.move('/hq/boxroom',{box:volume.box})">{{volume.box}} · {{volume.box_slot}} 格</button>
                <span v-else>未入柜</span>
              </dd>
              <dt>备注</dt><dd>{{volume.notes||'—'}}</dd>
            </dl>
          </div>
          <div class="surface">
            <h3 class="section-heading">原件小计</h3>
            <div class="grid-wrap">
              <table class="grid-table">
                <thead><tr><th>单据</th><th>期间</th><th class="num">件数</th><th class="num">数量</th><th class="num">票面金额</th><th class="num">税额</th></tr></thead>
                <tbody>
                  <tr v-for="c in volume.categories" :key="c.kind">
                    <td>{{c.title}}</td><td>{{bounds(c.first_day,c.last_day)}}</td><td class="num">{{numeric(c.documents)}}</td>
                    <td class="num">{{qty(c.qty_milli)}}</td><td class="num">{{money(c.amount,volume.currency)}}</td><td class="num">{{money(c.tax,volume.currency)}}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <footer class="paper-control">
              <span class="gloss">{{prepared?'营业额按销售和退货的有效凭单合计。':'缩印前可重新选取本期单据。'}}</span>
              <button class="btn-link" @click="tab='contents'">查件目</button>
            </footer>
          </div>
          <div class="surface" v-if="catalogue">
            <div class="section-heading">
              <h3 class="row-tight">总目回执<StateTag :value="catalogue.status" :terms="registerStates"/></h3>
              <button class="stub-number" @click="jump.move('/hq/film-index',{id:catalogue.code})">{{catalogue.code}}</button>
            </div>
            <div class="body-line">
              <span>第 {{catalogue.version_no}} 批 · {{stamp(catalogue.submitted)}}</span>
              <span>{{catalogue.signed_by||'待签收'}}　{{catalogue.memo}}</span>
            </div>
            <div class="body-line">
              <span>总目净额 {{money(catalogue.net,volume.currency,true)}}</span>
              <strong :class="catalogue.gap?'danger':'success'">与本卷相差 {{money(catalogue.gap,volume.currency,true)}}</strong>
            </div>
          </div>
          <div v-if="volume.access.length" class="surface">
            <div class="section-heading">
              <h3>调阅登记</h3><button class="btn-link" @click="jump.move('/hq/visits',{volume:id})">查看全部</button>
            </div>
            <div v-for="a of volume.access" class="body-line" :key="a.status">
              <StateTag :terms="usage" :value="a.status"/><span>{{a.requests}} 次 · {{a.copies}} 联</span>
            </div>
          </div>
        </template>
        <Contents v-if="tab==='contents'" :volume="volume" @show="n=>doc=n" @page="go" @print="press"/>
        <Plates v-if="tab==='pages'" :key="page" :volume="volume" :initial="page" @show="n=>doc=n"/>
        <Inspection v-if="tab==='inspect'" :volume="volume" @refresh="update" @show="n=>doc=n"/>
        <div v-if="tab==='events'" class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>经办</th><th>办理</th><th>凭据</th><th>备注</th></tr></thead>
            <tbody><tr v-for="e in volume.events" :key="e.id">
              <td>{{e.actor}} · {{e.branch}}<span class="aux nowrap">{{stamp(e.occurred)}}</span></td>
              <td>{{directions[e.event]||e.event}}</td><td class="mono">{{e.reference||'—'}}</td>
              <td>{{e.notes||'—'}}</td>
            </tr></tbody>
          </table>
        </div>
        <Slip v-if="doc" :volume="id" :serial="doc" :total="volume.originals" can-open-page @close="doc=0" @page="go"/>
        <Press v-if="duplicates" :serials="duplicates" :volume="volume" @close="duplicates=undefined" @done="duplicates=undefined;update()"/>
        <Housing v-if="housing" :film="volume" @close="housing=false" @refresh="update"/>
        <OfficeNote v-if="action" :title="labels[action]" :subtitle="volume.label" :confirm="labels[action]"
          :pending="working" :error="reason" :danger="action==='withdraw'" @save="text=>save(action,text)" @close="action='';reason=''">
          <label v-if="action==='seal'" class="field"><span>保管期末</span><input type="date" v-model="until"></label>
          <p v-if="action==='rescan'" class="gloss">按上次范围重取现行单据，并撤下已印的页样。</p>
          <p v-if="action==='publish'" class="gloss">递送卷首及机内卡。原始正文由营业店保管。</p>
        </OfficeNote>
      </div>
    </AsyncState>
    <template #actions v-if="volume">
      <button v-if="prepared" class="btn-link" @click="tab='inspect'"><CheckCheck :size="15"/>复阅 {{volume.assessments.length}} 次</button>
      <span class="grow"/>
      <button v-for="(a,i) in actions" :key="a" :disabled="working" :class="i===actions.length-1?'btn-primary':'btn'" @click="handle(a)">
        <Send v-if="a==='publish'" :size="15"/><Stamp v-if="a==='seal'" :size="15"/>{{labels[a]}}
      </button>
      <button v-if="!actions.length" class="btn" @click="emit('close')">关闭</button>
    </template>
  </Modal>
</template>
