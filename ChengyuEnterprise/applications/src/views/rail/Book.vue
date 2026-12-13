<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { currency } from '@/core/station'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { money, stamp } from '@/core/format'
import {
  measures, offers, position, remarks, sources, states, type Booklet, type Box, type Comparison, type Run,
} from '@/core/rail'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import Delivery from './Delivery.vue'
import Exchange from './Exchange.vue'
import Placard from './Placard.vue'

const props=defineProps<{id:string;batch?:string}>()
const emit=defineEmits<{close:[];change:[];open:[string]}>()
const path='rail/orders/'+props.id
const {data:doc,loading,error,refresh}=useRead<Booklet>(path,current())
const tab=ref(props.batch?'batches':'document')
const row=ref(0)
const latest=computed(()=>doc.value?.items[row.value])
const comparison=useRead<Comparison>(path+'/compare',current(),()=>tab.value==='compare')
const box=useRead<Box>(()=>'rail/panels/'+doc.value?.panel,current(),()=>!!doc.value)
const cycle=ref(props.batch||'')
const number=computed(()=>cycle.value||doc.value?.cycles.at(-1)?.id||'')
const modal=ref('')
const descriptions:Record<string,string>={
  approve:'核准编版',return:'退回编版',withdraw:'撤销编版',reissue:'按当前档案重编',send:'下发签面',
}
const {working,perform,reason}=useAction()
const controls=computed(()=>['draft','approved'].includes(doc.value?.status||''))
const ready=computed(()=>['approved','on_air','partial','withdrawn'].includes(doc.value?.status||''))
const memo=ref('')
const trace=ref(false)
const hold=ref(false)
const positions=ref<number[]>([])
const defer=ref<number[]>([])
const detail=ref(false)
const chosen=computed(()=>doc.value?.items.filter(r=>positions.value.includes(r.position))||[])
const tabs={document:'编版明细',compare:'档案比对',exchange:'纸签与机读卡',batches:'下发批次'}
function begin(type:string){
  reason.value=''
  memo.value=''
  detail.value=false
  defer.value=[]
  trace.value=!!box.data.value?.trace
  hold.value=!!box.data.value?.signoff
  modal.value=type
}
function update(){
  emit('change')
  refresh()
  if(tab.value==='compare')comparison.refresh()
}
function send(){
  perform(async()=>{
    const action=modal.value
    const comment={memo:memo.value}
    if(action==='send'){
      const result=await issue<Run>(path+'/send',{
        ...comment,positions:positions.value,trace:trace.value,hold:hold.value,defer:detail.value?defer.value:[],
      })
      cycle.value=result.id
      tab.value='batches'
      positions.value=[]
      notify('控制盒已接单',result.id+' · 完成 '+result.sent+' 张，暂留 '+result.held+' 张')
    }else if(action==='reissue'){
      const next=await issue<Booklet>(path+'/reissue',{
        ...comment,addresses:chosen.value.map(r=>r.address),
      })
      notify('已按当前档案重编',next.id+' · 第 '+next.generation+' 版')
      emit('open',next.id)
    }else{
      doc.value=await issue<Booklet>(path+'/review',{...comment,action})
      notify('已办理'+descriptions[action],props.id)
    }
    modal.value=''
    update()
  },true)
}
</script>

<template>
  <Modal :title="doc?.title||'编版单'" :subtitle="id" size="xl" @close="emit('close')">
    <AsyncState :loading="loading&&!doc" :error="error" @retry="refresh">
      <div v-if="doc" class="stack">
        <div class="actions">
          <h3>{{doc.panel}}　第 {{doc.generation}} 版</h3>
          <StateTag :value="doc.status" :terms="states"/>
          <span>营业日 {{doc.day}}　{{doc.pieces}} 张 · 换价 {{doc.price_changes}}</span>
          <span class="grow"/>
          <span class="subtle">{{sources[doc.origin]||doc.origin}} · {{doc.issuer}}　{{stamp(doc.compiled)}}</span>
        </div>
        <p v-if="doc.caption||doc.template||doc.original" class="subtle">
          {{doc.caption}}　{{doc.template}}　{{doc.original}}
        </p>
        <p v-if="doc.signer">签署　{{doc.signer}}　{{stamp(doc.signature)}}　{{doc.finding}}</p>
        <nav class="tabs">
          <button v-for="(label,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">
            {{label}}{{k==='batches'?' '+doc.cycles.length:''}}
          </button>
        </nav>
        <template v-if="tab==='document'">
          <div v-if="latest" class="triple">
            <div><p>签位 {{position(latest.address)}} · 上次实显</p><Placard :screen="latest.prior"/></div>
            <div><p>本版签样 · {{offers[latest.method]}}</p><Placard :screen="latest.samples"/></div>
            <div><p>本版回条 · {{latest.last_memo||'未领'}}</p>
              <Placard :screen="latest.film" :mask="latest.film?'':'未写入'"/>
            </div>
          </div>
          <div class="surface grid-wrap lines">
            <table class="grid-table small">
              <thead><tr><th>签位</th><th>品名</th><th>来源</th><th>单位</th><th class="num">档案价</th>
                <th class="num">签样价</th><th class="num">实显价</th><th>回条</th></tr></thead>
              <tbody><tr v-for="(r,i) in doc.items" :key="r.position" :class="{picked:row===i}">
                <td><div class="row-tight">
                  <input v-model="positions" type="checkbox" :value="r.position" :aria-label="'选签位 '+r.address">
                  <button class="btn-link" @click="row=i">{{position(r.address)}}</button>
                </div></td>
                <td>{{r.samples.title}}<p class="subtle">{{r.sku}}</p></td>
                <td>{{r.source.source}}<p class="subtle">{{offers[r.method]}}</p></td><td>{{measures[r.samples.unit]}}</td>
                <td class="num">{{money(r.listed,currency)}}</td><td class="num">{{money(r.display,currency)}}</td>
                <td class="num">{{money(r.film?.price,currency)}}</td>
                <td><StateTag :value="r.outcome" :terms="states"/></td>
              </tr></tbody>
            </table>
          </div>
        </template>
        <AsyncState v-if="tab==='compare'" :loading="comparison.loading.value" :error="comparison.error.value"
          @retry="comparison.refresh">
          <p>按 {{comparison.data.value?.day}} 对照当前绑定、取价和机上印次。变更 {{comparison.data.value?.changes}} 处。</p>
          <div class="surface grid-wrap">
            <table class="grid-table">
              <thead><tr><th>签位</th><th>原货号</th><th>现货号</th><th>当前取价</th>
                <th class="num">原价</th><th class="num">现价</th><th>核对</th></tr></thead>
              <tbody><tr v-for="r in comparison.data.value?.items" :key="r.position">
                <td>{{position(r.address)}}</td><td>{{r.sku}}</td><td>{{r.current||'—'}}</td><td>{{r.rate||'—'}}</td>
                <td class="num">{{money(r.amount,currency)}}</td><td class="num">{{money(r.price,currency)}}</td>
                <td :class="{warn:!r.valid}">{{remarks(r.issues)||'相符'}}</td>
              </tr></tbody>
            </table>
          </div>
        </AsyncState>
        <Exchange v-if="tab==='exchange'" :id="id" :day="doc.day"/>
        <template v-if="tab==='batches'">
          <div v-if="doc.cycles.length" class="actions">
            <button v-for="r in doc.cycles" :key="r.id" :class="r.id===number?'btn-primary':'btn'" @click="cycle=r.id">
              第 {{r.sequence}} 批 · {{r.sent}} / {{r.total}}
            </button>
          </div>
          <Delivery v-if="number" :key="number" :id="number" @change="update"/>
          <AsyncState v-else empty inline label="本版尚未下发"/>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="doc">
        <button class="btn" @click="begin('reissue')">重编{{positions.length?'选中项':''}}</button>
        <button v-if="controls" class="btn-link" @click="begin('withdraw')">撤销</button>
        <button v-if="positions.length" class="btn-link" @click="positions=[]">清除选中 {{positions.length}}</button>
        <span class="grow"/>
        <button class="btn" @click="emit('close')">关闭单据</button>
        <button class="btn" v-if="doc.status==='draft'" @click="begin('return')">退回</button>
        <button class="btn-primary" v-if="doc.status==='draft'" @click="begin('approve')">复核签样</button>
        <button class="btn-primary" v-if="ready" @click="begin('send')">
          下发{{positions.length?positions.length+' 张':'价签'}}
        </button>
      </template>
    </template>
  </Modal>
  <Modal v-if="modal&&doc" :title="descriptions[modal]" :subtitle="id+' · '+doc.panel"
    :submit="modal==='approve'?'确认核准':modal==='send'?'开始下发':'确认办理'" :pending="working" :error="reason"
    @close="modal=''" @submit="send">
    <div class="stack">
      <template v-if="modal==='send'">
        <p>{{chosen.length?'本次下发选中 '+chosen.length+' 张':'本次下发待发及需重试的签位'}}</p>
        <label class="row-tight"><input type="checkbox" v-model="trace">逐行校样</label>
        <label class="row-tight"><input type="checkbox" v-model="hold" :disabled="!!box.data.value?.signoff">暂留整批回条</label>
        <label v-if="!hold" class="row-tight"><input type="checkbox" v-model="detail">指定签位暂留</label>
        <div v-if="!hold&&detail" class="form-grid three">
          <label class="row-tight" v-for="r in chosen.length?chosen:doc.items" :key="r.position">
            <input v-model="defer" type="checkbox" :value="r.address">{{position(r.address)}}
          </label>
        </div>
      </template>
      <p v-else-if="modal==='reissue'">按当前绑定和门店营业日重新取价，生成新编版，原单仍可调阅。</p>
      <p v-else>第 {{doc.generation}} 版共 {{doc.pieces}} 张，签署意见对整份编版单生效。</p>
      <label class="field"><span>办理意见</span><textarea autofocus rows="2" v-model.trim="memo"/></label>
    </div>
  </Modal>
</template>

<style scoped>
.triple { display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px }
.triple p { color:var(--quiet);margin-bottom:6px }
.lines { max-height:38vh;overflow:auto }
.picked { background:var(--mist) }
.warn { color:var(--copper-dark) }
@media(max-width:880px){.triple{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
