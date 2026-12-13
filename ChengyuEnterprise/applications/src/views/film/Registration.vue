<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CheckCheck, ChevronRight, RefreshCw } from 'lucide-vue-next'
import { bounds, models, purposes, categories, registerStates, usage, sizes, type Loan, type Registered } from '@/core/film'
import { shortName, current, issue } from '@/core/district'
import { money, stamp, numeric } from '@/core/format'
import { shopId } from '@/core/station'
import { useJump } from '@/core/params'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import CatalogueSearch from './CatalogueSearch.vue'

const props=defineProps<{code:string;counter?:boolean}>()
const emit=defineEmits<{close:[];updated:[];created:[receipt:Loan]}>()
const changes:Record<string,string[]>={
  received:['cancelled','returned','listed'],listed:['retired','suspended'],suspended:['retired','returned','listed'],
}
const labels:Record<string,string>={
  listed:'确认列册',cancelled:'撤件',returned:'退回门店',suspended:'暂停调阅',retired:'注销登记',
}
const steps:Record<string,string>={deliver:'递送',sign:'签收',replaced:'替换',location:'位置更新'}
const jump=useJump()
const key=ref(props.code)
const {data:item,loading,error,refresh}=useRead<Registered>(()=>'film-index/'+key.value,current())
const {reason,perform,working}=useAction()
const action=ref('')
const tab=ref('overview')
const decisions=computed(()=>changes[item.value?.status||'']||[])
watch(()=>props.code,id=>{key.value=id})
function save(text:string) {
  perform(async()=>{
    const reply=await issue<Registered>('film-index/'+key.value+'/change',{status:action.value,memo:text})
    notify('已办理'+labels[action.value],reply.label)
    item.value=reply
    emit('updated')
    action.value=''
    tab.value='overview'
  },true)
}
</script>

<template>
  <Modal :title="item?.label||'总目登记'" :subtitle="key" drawer size="xl" @close="emit('close')">
    <template #extra><button class="btn-icon" aria-label="刷新登记" @click="refresh"><RefreshCw :size="16"/></button></template>
    <AsyncState :loading="loading&&!item" :error="error" @retry="refresh">
      <div v-if="item" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="item.status" :terms="registerStates"/>
            <strong>{{shortName(item.home)}} · {{item.section||'营业处'}}</strong>
          </div>
          <span>{{bounds(item.start_day,item.through)}} · 第 {{item.version_no}} 批</span>
        </div>
        <nav class="tabs">
          <button :aria-pressed="tab==='overview'" @click="tab='overview'">收件单</button>
          <button :aria-pressed="tab==='directory'" @click="tab='directory'">卷内检索</button>
          <button :aria-pressed="tab==='history'" @click="tab='history'">签收与批次</button>
          <button :aria-pressed="tab==='notices'" @click="tab='notices'">调阅 {{item.issues.length}}</button>
        </nav>
        <template v-if="tab==='overview'">
          <dl class="paper-band dark">
            <div><dt>原件</dt><dd>{{numeric(item.originals)}}<span>份</span></dd></div>
            <div><dt>底片</dt><dd>{{numeric(item.leaves)}}<span>页</span></dd></div>
            <div><dt>营业金额 · {{item.currency}}</dt><dd>{{money(item.net,item.currency)}}</dd></div>
            <div><dt>含税额</dt><dd>{{money(item.tax,item.currency)}}</dd></div>
          </dl>
          <div class="split-fields">
            <dl class="slip-rows">
              <dt>营业卷号</dt>
              <dd>
                <button v-if="!counter&&shopId===item.home" class="stub-number" @click="jump.move('/hq/films',{id:item.volume})">{{item.volume}}</button>
                <span class="mono" v-else>{{item.volume}}</span>
              </dd>
              <dt>联次</dt><dd>{{purposes[item.purpose]}}</dd>
              <dt>机型</dt><dd>JB {{item.edition}}　{{models[item.model]}}</dd>
              <dt>正文长度</dt><dd>{{sizes(item.bytes_used)}}</dd>
              <dt>柜位</dt><dd>{{item.box?item.box+' 第 '+item.slot+' 格':'未报位置'}}</dd>
            </dl>
            <dl class="slip-rows">
              <dt>递送</dt><dd>{{item.sender}}　{{stamp(item.submitted)}}</dd>
              <dt>签收</dt><dd>{{item.signed_by||'—'}}　{{stamp(item.signed)}}</dd>
              <dt>保管至</dt><dd>{{item.hold_until||'未报'}}</dd>
              <dt>意见</dt><dd>{{item.memo||'—'}}</dd>
            </dl>
          </div>
          <div class="surface">
            <div class="section-heading">
              <h3>卷面与总目</h3>
              <strong :class="item.gap||item.tax_gap?'danger':'success'">{{item.gap||item.tax_gap?'金额有差异':'收件金额相符'}}</strong>
            </div>
            <div class="grid-wrap">
              <table class="grid-table">
                <thead><tr><th>项目</th><th class="num">卷面数</th><th class="num">总目数</th><th class="num">差额</th></tr></thead>
                <tbody>
                  <tr><td>营业净额</td><td class="num">{{money(item.paper_net,item.currency)}}</td>
                    <td class="num">{{money(item.net,item.currency)}}</td><td class="num">{{money(item.gap,item.currency)}}</td></tr>
                  <tr><td>税额</td><td class="num">{{money(item.paper_tax,item.currency)}}</td>
                    <td class="num">{{money(item.tax,item.currency)}}</td><td class="num">{{money(item.tax_gap,item.currency)}}</td></tr>
                </tbody>
              </table>
            </div>
          </div>
          <div class="surface">
            <div class="section-heading">
              <h3>收件清单</h3><button class="btn-link" @click="tab='directory'">检索原件<ChevronRight :size="15"/></button>
            </div>
            <div v-for="p of item.parts" :key="p.kind" class="body-line">
              <strong>{{categories[p.kind]}}</strong>
              <span class="gloss">{{numeric(p.entries)}} 份 · 页码 {{p.first_page}}–{{p.last_page}}</span>
              <span class="num">{{money(p.amount,item.currency,true)}}</span>
            </div>
          </div>
        </template>
        <CatalogueSearch v-if="tab==='directory'" :folder="item.code" :eligible="item.status==='listed'"
          @created="r=>emit('created',r)" @folder="id=>key=id"/>
        <template v-if="tab==='history'">
          <div class="surface">
            <h3 class="section-heading">经办记录</h3>
            <div class="body-line" v-for="event in item.history" :key="event.serial">
              <div><strong>{{steps[event.kind]}} · {{event.user_name}}</strong><span class="aux">{{stamp(event.changed)}}</span></div>
              <span>{{event.note}}</span><StateTag :terms="registerStates" :value="event.new_status"/>
            </div>
          </div>
          <div class="surface">
            <h3 class="section-heading">同卷批次</h3>
            <div class="body-line" v-for="v in item.versions" :key="v.code">
              <span>第 {{v.version_no}} 批</span>
              <button class="stub-number" @click="key=v.code">{{v.code}}</button>
              <span>{{stamp(v.submitted)}}</span><StateTag :value="v.status" :terms="registerStates"/>
            </div>
          </div>
        </template>
        <AsyncState v-if="tab==='notices'" :empty="!item.issues.length" label="还没有调阅回单">
          <div class="surface">
            <div class="body-line" v-for="n in item.issues" :key="n.notice">
              <button v-if="!counter" class="stub-number" @click="jump.move('/hq/visits',{id:n.notice})">{{n.notice}}</button>
              <span v-else class="mono">{{n.notice}}</span>
              <span>{{shortName(n.outlet)}} · {{n.reader}}</span>
              <span>{{stamp(n.issued)}} · 印 {{n.impressions}} 联</span><StateTag :value="n.status" :terms="usage"/>
            </div>
          </div>
        </AsyncState>
        <OfficeNote v-if="action" :title="labels[action]" :subtitle="item.code" :confirm="labels[action]"
          :pending="working" :error="reason" :danger="action==='retired'" @close="action='';reason=''" @save="save">
          <p v-if="action==='listed'" class="gloss">列册后各门店可根据本目录申请调阅，原有同卷批次转入历史。</p>
        </OfficeNote>
      </div>
    </AsyncState>
    <template #actions v-if="!counter&&decisions.length">
      <button v-for="name of decisions" :key="name" :class="name==='listed'?'btn-primary':'btn'" @click="action=name">
        <CheckCheck v-if="name==='listed'" :size="16"/>{{labels[name]}}
      </button>
    </template>
  </Modal>
</template>
