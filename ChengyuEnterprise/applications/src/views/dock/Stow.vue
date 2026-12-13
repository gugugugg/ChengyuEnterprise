<script setup lang="ts">
import { computed,ref,onMounted } from 'vue'
import { Printer } from 'lucide-vue-next'
import { actions,areas,change,dockScope,kilograms,cube,printRoute,routable,
  type Visit,type Proposal,type Route,type Pallets } from '@/core/receiving'
import { qty,numeric } from '@/core/format'
import { useAction,notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import AsyncState from '@/shared/AsyncState.vue'
import PackingRow from './PackingRow.vue'

const props=defineProps<{visit:Visit}>()
const emit=defineEmits<{changed:[];carton:[sku:string]}>()
const {perform,working,reason}=useAction()
const section=ref('')
const single=ref(false)
const preview=ref<Proposal>()
const cargo=ref<Pallets>()
const route=useRead<Route>(()=>'inbound/visits/'+props.visit.id+'/putaway',dockScope())
const plan=computed(()=>route.data.value)
const active=computed(()=>routable.includes(props.visit.stage))
const held=computed(()=>props.visit.locations.some(r=>r.status==='held'))
const moves=computed(()=>preview.value?.moves||plan.value?.route.flatMap(l=>l.tasks)||[])
const totals=computed(()=>cargo.value?.totals)
function measure(){
  perform(async()=>{
    cargo.value=await change<Pallets>(props.visit.id,'pallets')
  },true)
}
function choose(save=false) {
  perform(async()=>{
    const result=await change<Proposal>(props.visit.id,save?'reserve':'suggest',{
      one_bin:single.value,section:section.value||undefined,
    })
    if(save){
      preview.value=undefined
      notify('已登记预留',result.moves.length+' 个上架任务')
      emit('changed')
      await route.refresh()
    }else preview.value=result
  },true)
}
function release(){
  perform(async()=>{
    await change(props.visit.id,'release')
    notify('预留已交回',props.visit.id)
    preview.value=undefined
    emit('changed')
    await route.refresh()
  },true)
}
onMounted(measure)
defineExpose({measure})
</script>

<template>
  <div class="stack">
    <div class="actions">
      <b>预约装载</b><span class="subtle">以当前外箱和托盘尺寸核载</span>
      <span class="grow"/><button class="btn-link" :disabled="working" @click="measure">重算装载</button>
    </div>
    <div v-if="totals" class="surface">
      <dl class="paper-band">
        <div><dt>外箱</dt><dd>{{numeric(totals.cartons)}}<span>箱</span></dd></div>
        <div><dt>托盘</dt><dd>{{totals.boards}}<span>块</span></dd></div>
        <div><dt>体积</dt><dd>{{cube(totals.volume)}}<span>m³</span></dd></div>
        <div><dt>含托毛重</dt><dd>{{kilograms(totals.gross)}}<span>kg</span></dd></div>
        <div><dt>未能装托</dt><dd>{{totals.unplanned}}<span>箱</span></dd></div>
      </dl>
      <details v-for="r in cargo?.rows" :key="r.line">
        <summary>
          {{r.name}}　{{areas[r.area]}} · 每箱 {{qty(r.per_case)}}　{{r.cartons}} 箱
          · {{r.fit?r.pallets+' 托':'无法装托'}}
        </summary>
        <PackingRow :row="r"/>
        <button class="btn-link" @click="emit('carton',r.sku)">实物箱规</button>
      </details>
    </div>
    <div class="actions">
      <b>{{preview?'试排结果':'上架指引'}}</b>
      <template v-if="active">
        <input v-model.trim="section" style="width:8em" type="search" aria-label="限定库区" placeholder="货位前缀" @input="preview=undefined">
        <label class="row-tight"><input type="checkbox" v-model="single" @change="preview=undefined">同项不分位</label>
        <button class="btn" :disabled="working" @click="choose()">试排库位</button>
        <button v-if="preview" class="btn-primary" :disabled="!preview.moves.length||working" @click="choose(true)">确认占位</button>
      </template>
      <span class="grow"/>
      <button v-if="preview" class="btn-link" @click="preview=undefined">查看现有指引</button>
      <button v-if="held" class="btn-link" :disabled="working" @click="release">交回预留</button>
      <button v-if="!preview&&plan?.tasks" class="btn" @click="printRoute(plan)"><Printer :size="15"/>打印指引</button>
    </div>
    <div v-if="reason" role="alert" class="form-error">{{reason}}</div>
    <div v-for="row in preview?.unplaced" :key="row.line">
      {{row.name}} 尚有 {{row.cartons}} 箱未排，数量 {{qty(row.qty_milli)}}。
    </div>
    <AsyncState inline :loading="route.loading.value" :error="route.error.value" :empty="!moves.length"
      label="暂无上架安排" @retry="route.refresh">
      <div class="grid-wrap"><table class="grid-table">
        <thead><tr><th>动线</th><th>货位</th><th>货号</th><th>批号</th><th class="num">数量</th>
          <th class="num">箱数</th><th class="num">毛重 kg</th><th class="num">体积 m³</th><th>进度</th></tr></thead>
        <tbody><tr v-for="r in moves" :key="r.line+'-'+r.piece">
          <td>{{r.route}}</td><td><b>{{r.bay}}</b></td><td>{{r.sku}}</td><td>{{r.batch}}</td>
          <td class="num">{{qty(r.qty_milli)}}</td><td class="num">{{r.cartons}}</td>
          <td class="num">{{kilograms(r.weight)}}</td><td class="num">{{cube(r.volume)}}</td>
          <td>{{preview?'试排':actions[r.status]}}</td>
        </tr></tbody>
      </table></div>
    </AsyncState>
  </div>
</template>

<style scoped>
details { padding: 12px var(--space); border-top: 1px solid var(--line) }
summary { cursor: pointer; color: var(--port) }
</style>
