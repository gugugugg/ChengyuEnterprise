<script setup lang="ts">
import { computed, reactive, ref, shallowRef, watch } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { currency, today, shopId, stores } from '@/core/station'
import { type Dimensions, reportNumber } from '@/core/reports'
import { amount, step, unitName, type Options, type Forecast, type Plan } from '@/core/targets'
import Modal from '@/shared/Modal.vue'
import Allocation from './Allocation.vue'

type Pin={store:string;day:string;target:string}
type Row={
  ref:string;metric:string;method:string;target:string;department:string
  scope:string;remarks:string;fixed:Pin[];factors:Record<string,string>
}
const props=defineProps<{dictionary:Options}>()
const emit=defineEmits<{close:[];saved:[id:string]}>()
const name=ref('')
const month=ref(today.value.slice(0,7))
const custom=ref(false)
const from=ref(month.value+'-01')
const to=ref(today.value)
const source=ref('manual')
const scheme=ref('')
const metrics=ref(['net','tickets','margin'])
const method=ref('calendar')
const first=ref('')
const last=ref('')
const branches=ref([shopId.value])
const available=computed(()=>stores.value.filter(s=>s.currency===currency.value))
const budgets=['net','tickets','margin']
const {data}=useRead<Dimensions>('reports/dimensions',current())
const rows=reactive<Row[]>([])
const distribution=shallowRef<Forecast>()
const {perform,working,reason}=useAction()
const allocated=ref(false)
const historical=computed(()=>source.value==='manual'?rows.some(r=>r.method==='history'):method.value==='history')
function add(){
  const metric=Object.keys(props.dictionary.metrics).find(k=>!rows.some(r=>r.metric===k))||'net'
  rows.push({ref:props.dictionary.metrics[metric]||'',metric,method:'calendar',target:'',
    department:'',scope:'',remarks:'',fixed:[],factors:{}})
}
function assign(r:Row,event:Event){
  const next=(event.target as HTMLSelectElement).value
  if(r.ref===props.dictionary.metrics[r.metric])r.ref=props.dictionary.metrics[next]
  r.metric=next
}
function pin(r:Row){
  r.fixed.push({store:r.scope||branches.value[0],day:custom.value?from.value:month.value+'-01',target:''})
}
function fields(r:Row){
  const factor=Object.fromEntries(Object.entries(r.factors)
    .filter(([code,v])=>branches.value.includes(code)&&v!=='')
    .map(([code,value])=>[code,Math.round(Number(value)*100)]))
  return {
    ref:r.ref,metric:r.metric,method:r.method,department:r.department,
    stores:r.scope?[r.scope]:branches.value,remarks:r.remarks,
    amount:amount(r.target,r.metric,currency.value),
    fixed:r.fixed.map(p=>({store:p.store,day:p.day,amount:amount(p.target,r.metric,currency.value)})),
    factor,
  }
}
const payload=computed(()=>({
  name:name.value,branches:branches.value,
  ...(custom.value?{from:from.value,to:to.value}:{month:month.value}),
  ...(source.value==='manual'?{targets:rows.map(fields)}:{scheme:scheme.value,metrics:metrics.value,method:method.value}),
  ...(historical.value?{history_from:first.value,history_to:last.value}:{}),
}))
add()
watch(payload,()=>{distribution.value=undefined;allocated.value=false;reason.value=''}, {deep:true})
function send(){
  perform(async()=>{
    if(!distribution.value){
      distribution.value=await issue<Forecast>('targets/preview',payload.value)
      allocated.value=true
      return
    }
    const plan=await issue<Plan>('targets',payload.value)
    notify('已登记计划草案',plan.id)
    emit('saved',plan.id)
  },true)
}
</script>

<template>
  <Modal size="xl" title="拟定营业目标" :subtitle="'分配币种 '+currency+' · 可同时选取同币种的门店'"
    :submit="distribution?'保存草案':'试算分配'" :disabled="!branches.length" :pending="working" :error="reason"
    @submit="send" @close="emit('close')">
    <template #leading v-if="distribution">
      <button type="button" class="btn" @click="allocated=!allocated">{{allocated?'调整依据':'返回试算'}}</button>
    </template>
    <div v-if="allocated&&distribution" class="stack">
      <div class="actions">
        <h3>{{name}}</h3><span class="subtle">{{distribution.since}} 至 {{distribution.through}}</span>
      </div>
      <Allocation :plan="distribution" :dictionary/>
      <p class="subtle">按 {{distribution.items.length}} 项目标分解，共 {{distribution.lines.length}} 条营业日明细。历史取数 {{distribution.basis_days}} 条。</p>
      <p v-for="r in distribution.review" :key="r.ref+r.day+r.store" class="attention-line warn">
        {{shortName(r.store)}} · {{r.day}} · {{r.ref}}　{{r.reason==='closed'?'固定日在闭店期内':'该日未列入计划'}}
      </p>
      <p class="attention-line warn" v-if="distribution.negative.length">负值分配　{{distribution.negative.join('、')}}</p>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr><th>目标行</th><th>门店</th><th>品类</th><th>依据</th><th class="num">固定日数</th><th class="num">指标总量</th></tr></thead>
          <tbody><tr v-for="(r,i) in distribution.items" :key="i">
            <td>{{r.ref}}</td><td>{{r.stores.map(shortName).join('、')}}</td>
            <td>{{r.department||'全店'}}</td><td>{{dictionary.methods[r.method]}}</td>
            <td class="num">{{r.fixed.length}}</td><td class="num">{{reportNumber(r.amount,r.metric,currency)}}</td>
          </tr></tbody>
        </table>
      </div>
    </div>
    <div v-else class="stack">
      <div class="actions">
        <label class="field grow"><span>计划名称</span>
          <input required v-model.trim="name" placeholder="如 东区十二月营运计划" autofocus>
        </label>
        <label class="field"><span>编制方式</span><select v-model="source">
          <option value="manual">自主编制</option><option value="budget">集团预算</option>
        </select></label>
        <label class="field"><span>期间</span>
          <select v-model="custom"><option :value="false">按月</option><option :value="true">跨期</option></select>
        </label>
        <template v-if="custom">
          <label class="field"><span>开始</span><input type="date" required v-model="from"></label>
          <label class="field"><span>结束</span><input type="date" required v-model="to" :min="from"></label>
        </template>
        <label v-else class="field"><span>营业月</span><input type="month" required v-model="month"></label>
      </div>
      <div class="actions">
        <strong>适用门店</strong>
        <label v-for="s in available" class="row-tight" :key="s.id">
          <input type="checkbox" v-model="branches" :value="s.id">{{shortName(s.id)}}
        </label>
        <button type="button" class="btn-link" @click="branches=available.map(s=>s.id)">全选</button>
      </div>
      <template v-if="source==='manual'">
        <article v-for="(r,n) in rows" class="surface pad stack" :key="n">
          <div class="actions">
            <label class="field grow"><span>目标行 {{n+1}}</span><input required v-model.trim="r.ref"></label>
            <label class="field"><span>指标</span>
              <select :value="r.metric" @change="assign(r,$event)">
                <option v-for="(text,k) in dictionary.metrics" :key="k" :value="k">{{text}}</option>
              </select>
            </label>
            <label class="field"><span>目标值 · {{unitName(r.metric,currency)}}</span>
              <input type="number" :step="step(r.metric,currency)" v-model="r.target" required>
            </label>
            <label class="field"><span>分配依据</span>
              <select v-model="r.method"><option v-for="(v,k) in dictionary.methods" :key="k" :value="k">{{v}}</option></select>
            </label>
            <button type="button" class="btn-icon" :disabled="rows.length===1" :aria-label="'删除目标行 '+(n+1)" @click="rows.splice(n,1)"><X :size="16"/></button>
          </div>
          <div class="actions">
            <label class="field-inline">门店<select v-model="r.scope">
              <option value="">所选各店</option>
              <option v-for="code in branches" :key="code" :value="code">{{shortName(code)}}</option>
            </select></label>
            <label class="field-inline">品类<select v-model="r.department">
              <option value="">全店</option>
              <option v-for="d in data?.departments" :key="d.code">{{d.name}}</option>
            </select></label>
            <input class="grow" v-model.trim="r.remarks" placeholder="分配说明" aria-label="分配说明">
            <button type="button" class="btn-link" @click="pin(r)">添加固定日</button>
          </div>
          <div v-for="(p,j) in r.fixed" :key="j" class="actions">
            <label class="field-inline">固定门店<select required v-model="p.store">
              <option v-for="code in r.scope?[r.scope]:branches" :key="code" :value="code">{{shortName(code)}}</option>
            </select></label>
            <label class="field-inline">日期<input type="date" required v-model="p.day"></label>
            <label class="field-inline">保留额度<input type="number" required :step="step(r.metric,currency)" v-model="p.target"></label>
            <button class="btn-link" type="button" @click="r.fixed.splice(j,1)">取消固定</button>
          </div>
          <details v-if="!r.scope&&branches.length>1">
            <summary>按门店指定分配系数</summary>
            <div class="actions">
              <label v-for="code in branches" :key="code" class="field-inline">
                {{shortName(code)}} <input type="number" step="0.01" placeholder="100" v-model="r.factors[code]" style="width:7em"> %
              </label>
            </div>
          </details>
        </article>
        <div><button class="btn" type="button" @click="add"><Plus :size="16"/>增加目标行</button></div>
      </template>
      <div v-else class="actions">
        <label class="field-inline">预算方案号<input v-model.trim="scheme" required></label>
        <label v-for="key in budgets" :key="key" class="row-tight">
          <input type="checkbox" :value="key" v-model="metrics">{{dictionary.metrics[key]}}
        </label>
        <label class="field-inline">分配依据<select v-model="method">
          <option v-for="(v,k) in dictionary.methods" :key="k" :value="k">{{v}}</option>
        </select></label>
      </div>
      <div v-if="historical" class="actions">
        <label class="field-inline">历史起日<input type="date" v-model="first"></label>
        <label class="field-inline">历史止日<input type="date" v-model="last"></label>
        <span class="subtle">未指定时取前八周</span>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
summary { color: var(--quiet); font-size:13px; cursor:pointer }
details[open] summary { margin-bottom:10px }
</style>
