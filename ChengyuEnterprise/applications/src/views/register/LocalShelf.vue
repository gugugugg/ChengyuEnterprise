<script setup lang="ts">
import { ref } from 'vue'
import { current, read } from '@/core/district'
import { columns, numberTypes, subjects, fieldText } from '@/core/register'
import { type Copies, type Local, type Printed, type SearchResult } from '@/core/editions'
import { today, currency } from '@/core/station'
import { useRead, useList } from '@/core/lists'
import { useAction } from '@/core/notices'
import { useJump } from '@/core/params'
import { shiftDays } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'
import SlipData from '@/shared/SlipData.vue'
import AsyncState from '@/shared/AsyncState.vue'
import SearchInput from '@/shared/SearchInput.vue'

const props=defineProps<{desk:string;family:string;initial:string}>()
defineEmits<{pack:[id:string]}>()
const jump=useJump()
const day=ref(today.value)
const until=ref(shiftDays(today.value,14))
const section=ref('')
const code=ref(props.initial)
const id=ref(0)
const validity=ref(false)
const compare=ref<SearchResult|null>()
const {working,perform,reason}=useAction()
const cards=useList<Local>('editions/cards',current(()=>({
  desk:props.desk,family:props.family,as_of:day.value,section:section.value,
})),{enabled:()=>!validity.value})
const archive=useRead<Copies>(()=>'editions/cards/'+id.value,current(()=>({desk:props.desk,family:props.family})),()=>!!id.value)
const expiry=useList<Printed&{name:string;local_no:string}>('editions/validity',current(()=>({
  desk:props.desk,family:props.family,from:day.value,to:until.value,
})),{enabled:validity})
if(props.initial)cards.search.value=props.initial
function lookup(number:string) {
  code.value=number
  perform(async()=>{
    const item=await read<SearchResult|null>('editions/lookup',{
      desk:props.desk,family:props.family,as_of:day.value,code:number,
    })
    compare.value=item||null
  },true)
}
</script>

<template>
  <div class="tools">
    <label class="row-tight">{{validity?'截止起日':'使用日'}} <input type="date" v-model="day"></label>
    <label class="row-tight" v-if="validity">至 <input type="date" v-model="until"></label>
    <template v-else>
      <SearchInput v-model="cards.search.value" @submit="cards.find" placeholder="本店编号、名称、对照号"/>
      <input v-model.trim="section" aria-label="部组" placeholder="部组">
    </template>
    <label class="row-tight"><input type="checkbox" v-model="validity">将到期号码</label>
  </div>
  <form class="tools" @submit.prevent="lookup(code)">
    <input v-model.trim="code" placeholder="扫描或输入柜面号码" aria-label="柜面号码" required>
    <button type="submit" class="btn" :disabled="working">按柜面取号</button>
    <span v-if="reason" class="form-error" role="alert">{{reason}}</span>
  </form>
  <RecordSet v-if="validity" :source="expiry" label="所选期间没有到期号码">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr><th>对照号</th><th>类别</th><th>本店编号</th><th>名称</th><th>最后使用日</th><th></th></tr></thead>
        <tbody><tr v-for="r in items" :key="r.assignment">
          <td>{{r.printed}}</td><td>{{numberTypes[r.channel]||r.channel}}</td>
          <td><button class="stub-number" @click="id=r.object_id">{{r.local_no}}</button></td>
          <td>{{r.name}}</td><td>{{r.ends}}</td><td><button class="btn-link" @click="lookup(r.printed)">取号</button></td>
        </tr></tbody>
      </table>
    </template>
  </RecordSet>
  <RecordSet v-else :source="cards" label="柜组没有匹配的册页" hint="请确认桌号、资料类别及装订情况。">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr><th>{{subjects[family]}}资料</th><th>部组</th><th v-if="family==='item'" class="num">售价</th>
          <th>版次</th><th>生效日</th><th>流水</th><th>领用包</th><th></th></tr></thead>
        <tbody><tr v-for="r in items" :key="r.object_id">
          <td><button class="btn-link" @click="id=r.object_id">{{r.name}}</button><p class="subtle mono">{{r.local_no}}</p></td>
          <td>{{r.section||'—'}}</td><td v-if="family==='item'" class="num">{{fieldText('price',r.body.price,currency)}}</td>
          <td>{{r.revision}}</td><td>{{r.starts}}</td><td>{{r.release_no}}</td>
          <td><button class="stub-number" @click="$emit('pack',r.pack)">{{r.pack}}</button></td>
          <td><button class="btn-link" @click="id=r.object_id">查历版</button></td>
        </tr></tbody>
      </table>
    </template>
  </RecordSet>
  <Modal v-if="id" title="在柜资料" size="lg" :subtitle="desk+' · 中心号 '+id" @close="id=0">
    <AsyncState :loading="archive.loading.value" :error="archive.error.value" @retry="archive.refresh">
      <div class="stack" v-if="archive.data.value">
        <details v-for="(r,i) in archive.data.value.editions" :key="r.revision" class="record" :open="!i">
          <summary>第 {{r.revision}} 版　{{r.starts}}　{{r.name}}</summary>
          <SlipData :data="r.body" :fields="columns"/>
        </details>
        <div class="surface grid-wrap"><table class="grid-table small">
          <thead><tr><th>对照号</th><th>类别</th><th>倍数</th><th>使用日</th><th>领用包</th></tr></thead>
          <tbody><tr v-for="r in archive.data.value.aliases" :key="r.assignment">
            <td>{{r.printed}}</td><td>{{numberTypes[r.channel]||r.channel}}</td><td>{{r.factor}}</td>
            <td>{{r.starts}} 至 {{r.ends||'长期'}}</td>
            <td><button class="stub-number" @click="id=0;$emit('pack',r.pack)">{{r.pack}}</button></td>
          </tr></tbody>
        </table></div>
      </div>
    </AsyncState>
    <template #actions><button class="btn-primary" @click="jump.move('/hq/master',{id,family})">查中心档案</button></template>
  </Modal>
  <Modal v-if="compare!==undefined" title="柜面取号" :subtitle="desk+' · '+day+' · '+code" @close="compare=undefined">
    <div v-if="compare" class="stack">
      <h3>{{compare.local_no}}　{{compare.name}}</h3>
      <p>{{numberTypes[compare.channel]||compare.channel}}　× {{compare.factor}}　·　第 {{compare.revision}} 版</p>
      <SlipData :data="compare.body" :fields="columns"/>
    </div>
    <p v-else class="gloss">该号码在本柜当日没有可用资料。</p>
  </Modal>
</template>
