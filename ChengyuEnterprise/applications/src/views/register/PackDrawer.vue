<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue, read } from '@/core/district'
import { columns, separate, subjects } from '@/core/register'
import { deskTitle, stages, type Check, type Cover, type Leaf } from '@/core/editions'
import { useList, useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { numeric, stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import SlipData from '@/shared/SlipData.vue'
import OfficeNote from '@/shared/OfficeNote.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];desk:[desk:string,family:string]}>()
const path='editions/packs/'+props.id
const {data:cover,loading,error,refresh}=useRead<Cover>(path,current())
const {working,reason,perform}=useAction()
const tab=ref('delivery')
const part=ref('')
const code=ref('')
const line=ref('')
const picks=ref('')
const hold=ref(false)
const repeat=ref(false)
const rejecting=ref(false)
const leaf=ref<Leaf>()
const balance=ref<Check>()
const received=computed(()=>['installed','declined'].includes(cover.value?.state||''))
const rows=useList<Leaf>(path+'/rows',current(()=>({
  part:part.value,local_no:code.value,line_no:line.value,
})),{enabled:()=>tab.value==='rows',size:15})
function act(operation:string,comment?:string) {
  perform(async()=>{
    const parts=separate(picks.value).map(Number)
    await issue(path+'/'+operation,{
      parts:parts.length?parts:undefined,repeat:repeat.value,hold_receipt:hold.value,comment,
    })
    const messages:Record<string,string>={receive:'收件完成',install:'册页已装订',reject:'已退件'}
    notify(messages[operation],props.id)
    rejecting.value=false
    picks.value=''
    hold.value=false
    repeat.value=false
    balance.value=undefined
    tab.value='delivery'
    emit('changed')
    await refresh()
  },true)
}
function send(id:string){
  perform(async()=>{
    await issue('editions/receipts/'+id+'/send')
    notify('回单已补寄',id)
    emit('changed')
    balance.value=undefined
    await refresh()
  },true)
}
function reconcile(){
  perform(async()=>{
    balance.value=await read<Check>(path+'/check')
    tab.value='delivery'
  },true)
}
</script>

<template>
  <Modal drawer size="lg" :title="cover?.title||'收卷'" :subtitle="id" :pending="working"
      :error="rejecting?'':reason" @close="emit('close')">
    <AsyncState :loading="loading&&!cover" :error="error" @retry="refresh">
      <div class="stack" v-if="cover">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="cover.state" :terms="stages"/>
            <span>{{subjects[cover.family]}} · {{cover.kind==='full'?'整册':'续页'}}　至流水 {{cover.high_mark}}</span>
          </div>
          <button class="btn-link" @click="emit('desk',cover.desk,cover.family)">{{deskTitle(cover.desk)}}</button>
        </div>
        <nav class="tabs">
          <button :aria-pressed="tab==='delivery'" @click="tab='delivery'">点收</button>
          <button :aria-pressed="tab==='rows'" @click="tab='rows'">册页</button>
          <button :aria-pressed="tab==='receipts'" @click="tab='receipts'">回单</button>
        </nav>
        <template v-if="tab==='delivery'">
          <dl class="paper-band dark">
            <div><dt>应收</dt><dd>{{numeric(cover.parts)}} <span>卷</span></dd></div>
            <div><dt>未收</dt><dd>{{numeric(cover.remaining)}} <span>卷</span></dd></div>
            <div><dt>资料行</dt><dd>{{numeric(cover.arrived)}}<span> / {{numeric(cover.entries)}}</span></dd></div>
            <div><dt>对照号</dt><dd>{{numeric(cover.filed)}}<span> / {{numeric(cover.tokens)}}</span></dd></div>
          </dl>
          <div v-if="cover.delivery.length" class="surface grid-wrap">
            <table class="grid-table">
              <thead><tr><th>卷号</th><th>到达</th><th class="num">行数</th><th class="num">对照号</th></tr></thead>
              <tbody><tr v-for="r in cover.delivery" :key="r.part">
                <td><button class="btn-link" @click="part=String(r.part);tab='rows'">第 {{r.part}} 卷</button></td>
                <td>{{stamp(r.arrived)}}</td><td class="num">{{numeric(r.n)}}</td><td class="num">{{numeric(r.aliases)}}</td>
              </tr></tbody>
            </table>
          </div>
          <p v-if="cover.note" class="gloss">{{cover.note}}</p>
          <div v-if="!received" class="stack">
            <div class="form-grid">
              <label class="field"><span>指定卷号</span>
                <input v-model.trim="picks" placeholder="空格分隔，默认领取余卷">
              </label>
              <label class="row-tight"><input type="checkbox" v-model="repeat">补领已收卷</label>
            </div>
            <label class="row-tight"><input type="checkbox" v-model="hold">签收或退件后暂留回单</label>
          </div>
          <div v-if="balance" class="surface">
            <div class="section-heading"><h3>中心复核</h3><span>余 {{balance.remaining_parts}} 卷</span></div>
            <div class="grid-wrap"><table class="grid-table small">
              <thead><tr><th>类别</th><th class="num">中心发出</th><th class="num">柜组收到</th><th class="num">未收</th><th class="num">中心待确认</th></tr></thead>
              <tbody>
                <tr><td>资料行</td><td class="num">{{balance.records}}</td><td class="num">{{balance.received_rows}}</td>
                  <td class="num">{{balance.row_gap}}</td><td class="num">{{balance.missing}}</td></tr>
                <tr><td>对照号</td><td class="num">{{balance.tokens}}</td><td class="num">{{balance.received_tokens}}</td>
                  <td class="num">{{balance.code_gap}}</td><td class="num">{{balance.omitted}}</td></tr>
              </tbody>
            </table></div>
          </div>
        </template>
        <div v-if="tab==='rows'" class="surface">
          <div class="tools">
            <input type="number" aria-label="卷号" placeholder="卷号" v-model="part">
            <input type="number" aria-label="行号" placeholder="行号" v-model="line">
            <input v-model.trim="code" aria-label="本店编号" placeholder="本店编号">
            <button class="btn-link" @click="part=line=code=''">清空</button>
          </div>
          <RecordSet :source="rows" compact label="未找到已收到的册页">
            <template #default="{items}">
              <table class="grid-table small">
                <thead><tr><th>卷 / 行</th><th>编号</th><th>生效日</th><th>版次</th><th>流水</th><th>对照号</th></tr></thead>
                <tbody><tr v-for="r in items" :key="r.line_no">
                  <td>{{r.part}} / {{r.line_no}}</td>
                  <td><button class="stub-number" @click="leaf=r">{{r.local_no}}</button><p class="subtle">{{r.body.name}}</p></td>
                  <td>{{r.starts}}</td><td>{{r.revision}}</td><td>{{r.release_no}}</td><td>{{r.aliases.length}}</td>
                </tr></tbody>
              </table>
            </template>
          </RecordSet>
        </div>
        <template v-if="tab==='receipts'">
          <article class="surface" v-for="r in cover.returns" :key="r.id">
            <div class="section-heading"><h3>{{r.id}}</h3><StateTag :value="r.decision" :terms="stages"/></div>
            <div class="body-line">
              <span>{{r.signed_by}}　{{stamp(r.signed_at)}}</span>
              <span>{{numeric(r.records)}} 行　{{numeric(r.tokens)}} 号</span>
            </div>
            <p v-if="r.comment" class="body-line">{{r.comment}}</p>
            <div class="body-line" v-if="r.dispatched_at">投递于 {{stamp(r.dispatched_at)}}</div>
            <div class="body-line" v-else><button class="btn-link" @click="send(r.id)">补寄回单</button></div>
          </article>
          <p class="gloss" v-if="!cover.returns.length">尚未办理签收或退件。</p>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="cover&&!working">
        <button v-if="!received" class="btn-link" @click="rejecting=true">退件</button>
        <span class="grow"></span>
        <button class="btn" @click="reconcile">中心复核</button>
        <button v-if="!received&&(cover.remaining||repeat)" class="btn-primary" @click="act('receive')">收卷</button>
        <button v-if="cover.state==='collected'" class="btn-primary" @click="act('install')">装订并签收</button>
        <button v-if="received" class="btn-primary" @click="tab='receipts'">查回单</button>
      </template>
    </template>
  </Modal>
  <OfficeNote v-if="rejecting" title="退回资料" :subtitle="id" prompt="退件事由" danger
    :pending="working" :error="reason" @close="rejecting=false;reason=''" @save="act('reject',$event)"/>
  <Modal v-if="leaf" :title="leaf.local_no" :subtitle="id+' · 第 '+leaf.line_no+' 行'" size="lg" @close="leaf=undefined">
    <SlipData :data="{...leaf.body,aliases:leaf.aliases}" :fields="columns"/>
  </Modal>
</template>
