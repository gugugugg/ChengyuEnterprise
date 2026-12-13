<script setup lang="ts">
import { computed, ref } from 'vue'
import { BookCopy, PanelLeftOpen, Printer, ScanLine } from 'lucide-vue-next'
import { current } from '@/core/district'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import { money } from '@/core/format'
import { categories, serial, leaves, type IndexSlip, type Film, type RequestInfo } from '@/core/film'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Projector from './Projector.vue'
import Apply from './Apply.vue'

const props=defineProps<{volume:Film}>()
const emit=defineEmits<{page:[number:number];show:[serial:number];print:[numbers:number[]]}>()
const jump=useJump()
const kind=ref('')
const page=ref<number>()
const number=ref('')
const inspection=ref<'scroll'|'project'>()
const selected=ref<IndexSlip[]>([])
const request=ref<RequestInfo>()
const selection=computed(()=>selected.value.map(r=>r.serial))
const query=current(()=>({kind:kind.value,leaf:page.value,number:number.value}))
const contents=useList<IndexSlip>('films/'+props.volume.id+'/documents',query)
const allShown=computed(()=>contents.items.value.length>0&&contents.items.value.every(r=>selection.value.includes(r.serial)))
const cut=computed(()=>props.volume.leaves>0)
const sealed=computed(()=>['sealed','shelved','out'].includes(props.volume.state))
function toggle(row:IndexSlip) {
  const key=selection.value.indexOf(row.serial)
  if(key>=0) selected.value.splice(key,1)
  else selected.value.push(row)
}
function includePage() {
  const active=allShown.value
  for (const row of contents.items.value) {
    if (active===selection.value.includes(row.serial)) toggle(row)
  }
}
function apply() {
  request.value={
    volume:props.volume.id,label:props.volume.label,serials:selection.value,
    references:selected.value.map(s=>s.reference),source:'counter',
  }
}
</script>

<template>
  <div class="surface">
    <div class="tools">
      <SearchInput v-model="contents.search.value" placeholder="单号、经办人或题签" @submit="contents.find"/>
      <select v-model="kind" aria-label="原件种类">
        <option value="">全部单据</option>
        <option v-for="category of volume.categories" :key="category.kind" :value="category.kind">{{categories[category.kind]}}</option>
      </select>
      <input v-model.trim="number" aria-label="业务号及跟单" placeholder="业务号及跟单">
      <input v-if="cut" v-model.number="page" aria-label="底片页" type="number" min="1" :max="volume.leaves" placeholder="底片页">
      <button class="btn-link" @click="page=undefined;kind='';number='';contents.search.value=''">重置</button>
    </div>
    <div v-if="cut" class="paper-control">
      <div class="row-tight"><span>已选 {{selection.length}} 份</span><button v-if="selection.length" class="btn-link" @click="selected=[]">清空</button></div>
      <div class="actions">
        <button class="btn btn-small" @click="inspection='scroll'"><PanelLeftOpen :size="14"/>连续翻阅</button>
        <button class="btn btn-small" :disabled="selection.length<2" @click="inspection='project'"><BookCopy :size="14"/>并排放大</button>
        <button class="btn btn-small" :disabled="!selection.length" @click="emit('print',selection)"><Printer :size="14"/>复印</button>
        <button class="btn-primary btn-small" v-if="sealed" :disabled="!selection.length" @click="apply"><ScanLine :size="14"/>申请调阅</button>
      </div>
    </div>
    <RecordSet :source="contents" compact scroll>
      <template #default="{items}">
        <table class="grid-table">
          <thead>
            <tr>
              <th v-if="cut"><input type="checkbox" :checked="allShown" aria-label="选取本页单据" @change="includePage"></th>
              <th>编号</th><th>凭单与经办人</th><th>营业日</th>
              <th class="num">金额</th><th v-if="cut">底片页</th><th>事由</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in items" :key="row.serial">
              <td v-if="cut"><input type="checkbox" :aria-label="'选取 '+row.reference" :checked="selection.includes(row.serial)" @change="toggle(row)"></td>
              <td class="mono">{{serial(row.serial)}}</td>
              <td>
                <button class="stub-number" @click="emit('show',row.serial)">{{row.reference}}</button>
                <span class="aux">{{row.title}} · {{row.operator||'—'}}</span>
              </td>
              <td class="nowrap">{{row.day}}<span class="aux">{{row.occurred.slice(11,19)}}</span></td>
              <td class="num">{{money(row.amount,row.currency)}}</td>
              <td v-if="cut"><button class="btn-link" @click="emit('page',row.leaf)">{{leaves(row.leaf,row.span)}}</button></td>
              <td class="subject">{{row.subject}}</td>
            </tr>
          </tbody>
        </table>
      </template>
    </RecordSet>
    <Projector v-if="inspection" :volume="volume" :serials="selection" :scroll="inspection==='scroll'"
      @close="inspection=undefined" @show="n=>emit('show',n)"/>
    <Apply v-if="request" :request="request" @close="request=undefined" @created="item=>jump.move('/hq/visits',{id:item.id})"/>
  </div>
</template>

<style scoped>
input[type=number] { width:100px }
.subject { max-width:200px; overflow-wrap:anywhere }
</style>
