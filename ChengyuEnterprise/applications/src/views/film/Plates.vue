<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronLeft, ChevronRight, Rows3, ScanLine } from 'lucide-vue-next'
import { current } from '@/core/district'
import { bounds, serial, type Microfiche, type Leaf, type Roll, type Frame } from '@/core/film'
import { money } from '@/core/format'
import { useRead, useList } from '@/core/lists'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'

const props=defineProps<{volume:Roll;initial?:number}>()
const emit=defineEmits<{show:[serial:number]}>()
const page=ref(props.initial||1)
const chosen=ref<'layout'|'index'>(props.initial?'layout':'index')
const day=ref('')
const more=ref(false)
const refund=ref(false)
const url='films/'+props.volume.id+'/pages'
const source=useList<Leaf>(url,current(()=>({
  day:day.value,continued:more.value?1:undefined,refund:refund.value?1:undefined,
})),{enabled:()=>chosen.value==='index'})
const {data,loading,error,refresh}=useRead<Microfiche>(()=>url+'/'+page.value,current(),
  ()=>chosen.value==='layout'&&page.value>=1&&page.value<=props.volume.leaves)
const columns=computed(()=>data.value?.layout.columns||1)
const focus=ref(0)
const lane=ref(1)
const row=ref(1)
const picked=computed(()=>data.value?.items.find(n=>n.frame===focus.value))
function open(n:number) {
  page.value=n
  chosen.value='layout'
}
function select(part:Frame) {
  focus.value=part.frame
  lane.value=part.lane
  row.value=part.start_row
}
function identify() {
  focus.value=data.value?.items.find(r=>r.lane===lane.value&&row.value>=r.start_row
    &&row.value<r.start_row+r.line_count+r.resume+r.next)?.frame||0
}
watch(data,x=>{
  if(x?.items.length)select(x.items[0])
})
</script>

<template>
  <div class="surface">
    <div class="tools">
      <button class="btn" v-if="chosen==='layout'" @click="chosen='index'"><Rows3 :size="15"/>页码表</button>
      <template v-if="chosen==='layout'">
        <div class="row-tight">
          <button class="btn-icon" aria-label="上一页底片" :disabled="page<=1" @click="page--"><ChevronLeft :size="17"/></button>
          <input type="number" min="1" :max="volume.leaves" v-model.number="page" aria-label="底片页码">
          <span>/ {{volume.leaves}}</span>
          <button class="btn-icon" aria-label="下一页底片" :disabled="page>=volume.leaves" @click="page++"><ChevronRight :size="17"/></button>
        </div>
        <label class="row-tight">栏<select v-model="lane" @change="identify"><option v-for="i in columns" :key="i" :value="i">{{i}}</option></select></label>
        <label class="row-tight">行<input type="number" min="1" :max="volume.format.height" v-model.number="row" @input="identify"></label>
      </template>
      <template v-else>
        <input type="date" v-model="day" aria-label="所在页营业日">
        <label class="row-tight"><input type="checkbox" v-model="more">有接续</label>
        <label class="row-tight"><input type="checkbox" v-model="refund">有退款</label>
        <button class="btn-link" @click="day='';more=false;refund=false">重置</button>
        <span class="grow"/>
        <button class="btn" @click="open(1)"><ScanLine :size="16"/>从首页看</button>
      </template>
    </div>
    <RecordSet v-if="chosen==='index'" :source="source" compact>
      <template #default="{items}">
        <table class="grid-table">
          <thead><tr><th>底片页</th><th>营业日</th><th class="num">件数</th><th class="num">接续段</th>
            <th class="num">行 / 余行</th><th class="num">营业净额</th><th class="num">退款</th><th class="num">税</th></tr></thead>
          <tbody>
            <tr v-for="item in items" :key="item.leaf">
              <td><button class="btn-link" @click="open(item.leaf)">第 {{item.leaf}} 页</button></td>
              <td class="nowrap">{{bounds(item.first_day,item.last_day)}}</td><td class="num">{{item.entries}}</td>
              <td class="num">{{item.continued}}</td><td class="num">{{item.lines}} / {{item.blank}}</td>
              <td class="num">{{money(item.net,volume.currency)}}</td>
              <td class="num">{{money(item.refunded,volume.currency)}}</td><td class="num">{{money(item.tax,volume.currency)}}</td>
            </tr>
          </tbody>
        </table>
      </template>
    </RecordSet>
    <AsyncState v-else :loading="loading" :error="error" @retry="refresh">
      <template v-if="data">
        <div class="viewer">
          <div class="plate" :style="{gridTemplateColumns:'repeat('+columns+', minmax('+data.layout.width+'ch, 1fr))',
                                    gridTemplateRows:'repeat('+data.layout.height+', 1.62em)'}">
            <button v-for="part in data.items" :key="part.frame" :aria-pressed="part.frame===focus"
              :style="{gridColumn:part.lane,gridRow:part.start_row+' / span '+part.text.length}"
              :aria-label="serial(part.serial)+' '+part.reference" @click="select(part)" @dblclick="emit('show',part.serial)">
              <span>{{part.text.join('\n')}}</span>
            </button>
          </div>
        </div>
        <footer class="paper-control">
          <template v-if="picked">
            <div><strong>{{picked.title}} · {{picked.reference}}</strong>
              <span class="aux">{{picked.lane}} 栏　从第 {{picked.start_row}} 行起　正文 {{picked.line_count}} 行</span>
            </div>
            <button class="btn-primary" @click="emit('show',picked.serial)">查看第 {{picked.serial}} 张</button>
          </template>
          <span v-else class="gloss">此位置没有原件。</span>
        </footer>
      </template>
    </AsyncState>
  </div>
</template>

<style scoped>
input[type=number] { width:85px }
.viewer { padding:18px; background:#d9e4e5; overflow:auto; max-height:50vh }
.plate { display:grid; margin:auto; width:max-content; font:12px/1.62 Consolas,"NSimSun",monospace; gap:0 16px; background:#fcfcf6; padding:0 2ch; box-shadow:0 1px 5px #22424a1f }
.plate button { display:block; text-align:left; padding:0; border:0; color:#222c30; font:inherit; background:none; min-height:0; border-radius:1px }
.plate button[aria-pressed=true] { outline:1px solid var(--sea); background:#e8f4ed }
.plate button:hover { color:var(--sea) }
.plate button span { display:block; white-space:pre; font:inherit; padding-inline:1ch }
</style>
