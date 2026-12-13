<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus } from 'lucide-vue-next'
import { current } from '@/core/district'
import { masterStates, numberTypes, subjects, columns, type Alias, type Dossier, type Comparison } from '@/core/register'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { numeric, stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import SlipData from '@/shared/SlipData.vue'
import ChangeList from './ChangeList.vue'
import AliasForm from './AliasForm.vue'

const props=defineProps<{id:number}>()
const emit=defineEmits<{close:[];changed:[]}>()
const jump=useJump()
const path='register/objects/'+props.id
const tab=ref('dossier')
const base=ref(0)
const next=ref(0)
const edit=ref<Alias>()
const add=ref(false)
const {data:doc,error,loading,refresh}=useRead<Dossier>(path,current())
const comparison=useRead<Comparison>(path+'/history',current(()=>({base:base.value,revision:next.value})),
  ()=>tab.value==='history'&&!!next.value)
const count=computed(()=>doc.value?.aliases.length||0)
function open(version:number) {
  base.value=version-1
  next.value=version
  tab.value='history'
}
function toggle(row?:Alias){
  edit.value=row
  add.value=true
}
function changed(){
  add.value=false
  tab.value='aliases'
  refresh()
  emit('changed')
}
function go(id:string) {
  jump.move('/hq/register',{id})
}
</script>

<template>
  <Modal drawer size="lg" :title="doc?.title||'中心主档'" :subtitle="'中心号 '+id" @close="emit('close')">
    <AsyncState :loading="loading&&!doc" :error="error" @retry="refresh">
      <div v-if="doc" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="doc.state" :terms="masterStates"/>
            <span>{{subjects[doc.family]}}　·　{{doc.local_no}}　·　第 {{doc.revision}} 版</span>
          </div>
          <span class="gloss">{{doc.effective}} 生效</span>
        </div>
        <nav class="tabs">
          <button :aria-pressed="tab==='dossier'" @click="tab='dossier'">现行档</button>
          <button :aria-pressed="tab==='aliases'" @click="tab='aliases'">对照号 · {{count}}</button>
          <button :aria-pressed="tab==='history'" @click="open(doc.revision)">版次对比</button>
        </nav>
        <template v-if="tab==='dossier'">
          <div class="surface">
            <header class="section-heading"><h3>来源记录</h3><span>{{doc.ref_key}}</span></header>
            <div class="grid-wrap"><table class="grid-table small">
              <thead><tr><th>来源</th><th>原编号</th><th>首次交接</th><th>最近交接</th></tr></thead>
              <tbody>
                <tr v-for="s in doc.identities" :key="s.source+'-'+s.source_no">
                  <td>{{s.source==='chain'?'连锁主档':s.source}}</td><td>{{s.source_no}}</td>
                  <td><button class="stub-number" @click="go(s.first_batch)">{{s.first_batch}}</button></td>
                  <td><button class="stub-number" @click="go(s.current_batch)">{{s.current_batch}}</button></td>
                </tr>
              </tbody>
            </table></div>
          </div>
          <SlipData :data="doc.body" :fields="columns"/>
        </template>
        <template v-if="tab==='aliases'">
          <div class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>号码</th><th>类别</th><th class="num">倍数</th><th>起用日</th><th>截止日</th><th>签发人</th><th></th></tr></thead>
              <tbody><tr v-for="r in doc.aliases" :key="r.assignment">
                <td class="mono">{{r.display_text}}</td><td>{{numberTypes[r.channel]||r.channel}}</td>
                <td class="num">{{numeric(r.factor)}}</td><td>{{r.starts}}</td><td>{{r.ends||'长期'}}</td><td>{{r.issuer}}</td>
                <td><button class="btn-link" @click="toggle(r)">登记截止</button></td>
              </tr></tbody>
            </table>
          </div>
          <p class="gloss">表列截止日为最后一个可使用的营业日。</p>
        </template>
        <template v-if="tab==='history'">
          <div class="form-grid">
            <label class="field"><span>对照版次</span><select v-model.number="base">
              <option :value="0">建档前</option>
              <option v-for="v in doc.editions" :key="v.revision" :value="v.revision">第 {{v.revision}} 版 · {{v.effective}}</option>
            </select></label>
            <label class="field"><span>查阅版次</span><select v-model.number="next">
              <option v-for="v in doc.editions" :key="v.revision" :value="v.revision">第 {{v.revision}} 版 · {{v.effective}}</option>
            </select></label>
          </div>
          <AsyncState :loading="comparison.loading.value" :error="comparison.error.value" @retry="comparison.refresh">
            <ChangeList :changes="comparison.data.value?.changes" :left="base?'第 '+base+' 版':'建档前'" :right="'第 '+next+' 版'"/>
          </AsyncState>
          <article class="surface" v-for="v in doc.editions" :key="v.revision">
            <div class="section-heading">
              <h3>第 {{v.revision}} 版 · {{v.effective}}</h3>
              <button class="btn-link" @click="open(v.revision)">与上版比较</button>
            </div>
            <div class="body-line">
              <span>{{v.editor}}　{{stamp(v.changed_at)}}</span>
              <button class="stub-number" @click="go(v.batch_id)">{{v.batch_id}}</button>
            </div>
            <p v-if="v.reason" class="body-line">{{v.reason}}</p>
          </article>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="doc">
        <button class="btn" @click="jump.move('/hq/editions',{family:doc.family,code:doc.local_no})">查柜组领用</button>
        <button class="btn-primary" @click="toggle()"><Plus :size="16"/>添加对照号</button>
      </template>
    </template>
  </Modal>
  <AliasForm v-if="doc&&add" :data="doc" :ending="edit" @close="add=false" @done="changed"/>
</template>
