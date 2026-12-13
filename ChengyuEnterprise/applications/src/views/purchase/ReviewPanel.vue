<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Download,Pencil,Send } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { useRows,contains } from '@/core/slice'
import { operator,warehouseName } from '@/core/station'
import { qty,numeric,stamp,fromMinor,toMinor,amountStep,money } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Pager from '@/shared/Pager.vue'
import StateTag from '@/shared/StateTag.vue'
import Ask from '@/shared/Ask.vue'
import { type Plan,type PlanRow,stages,party,planCsv,planDoc } from './planning'
import PlanEdit from './PlanEdit.vue'
import PlanIssue from './PlanIssue.vue'
import PlanProgress from './PlanProgress.vue'

const props=defineProps<{id:string}>()
defineEmits<{close:[];open:[id:string]}>()
const {data:plan,loading,error,refresh}=useRead<Plan>(doc('planning/reviews',props.id))
const {working,perform,reason}=useAction()
const tab=ref('lines')
const action=ref('')
const query=ref('')
const mode=ref('')
const name=ref('')
const ceiling=ref('')
const editing=ref<PlanRow>()
const positions=ref<number[]>([])
const batch=ref<number[]>()
const logs=useRead<{
  seq:number;position?:number;note:string;stamp:string;operator:string;action:string
}[]>(doc('planning/reviews',props.id,'log'),{},()=>tab.value==='log')
const events:Record<string,string>={
  open:'建单',refresh:'重算',edit:'调整',submit:'提交',approve:'签发','send-back':'退议',
  cancel:'撤回',issue:'下发',reconcile:'核对进度',finish:'办结',carry:'追补',origin:'承接原计划',
}
const actions:Record<string,string>={
  refresh:'重算建议',submit:'提交审核',approve:'主管签发',return:'退回修改',cancel:'撤回计划',
}
const stage=computed(()=>plan.value?.stage||'')
const revise=computed(()=>['draft','submitted'].includes(stage.value))
const dispatch=computed(()=>['approved','partial'].includes(stage.value))
const needs=(r:PlanRow)=>r.selection==='include'&&r.remaining_milli>0
const rows=computed(()=>(plan.value?.lines||[]).filter(r=>{
  if(batch.value&&!batch.value.includes(r.position)) return false
  if(!contains(query.value,r.sku,r.name,r.category,r.supplier,party(r))) return false
  if(mode.value==='edit') return r.edited
  if(mode.value==='open') return needs(r)
  if(mode.value==='ignore') return r.selection!=='include'
  return true
}))
const {page,size,portion,count}=useRows(rows)
const {page:batchPage,size:batchSize,portion:grouped,count:n}=useRows(()=>plan.value?.batches||[])
const {page:logPage,size:logSize,portion:records,count:eventsCount}=useRows(()=>logs.data.value||[])
const total=computed(()=>plan.value?.totals)
const release=computed(()=>portion.value.filter(needs).map(r=>r.position))
const all=computed(()=>release.value.length>0&&release.value.every(p=>positions.value.includes(p)))
const cost=(amount:number|null)=>money(amount,plan.value!.currency)
watch([mode,query,batch],()=>page.value=1)
function toggle() {
  const was=all.value
  const selected=new Set(positions.value)
  for(const id of release.value) {
    if(was) selected.delete(id)
    else selected.add(id)
  }
  positions.value=[...selected]
}
function view(ids:number[]) {
  batch.value=ids
  mode.value=query.value=''
  tab.value='lines'
}
function rename() {
  const p=plan.value!
  name.value=p.name
  ceiling.value=p.ceiling===null?'':fromMinor(p.ceiling,p.currency)
  reason.value=''
  action.value='edit'
}
function apply() {
  perform(async()=>{
    const p=plan.value!
    const next=await post<Plan>(planDoc(p,'edit'),{
      operator:operator.value,name:name.value,
      ceiling:ceiling.value===''?null:toMinor(ceiling.value,p.currency),
    })
    saved(next)
  },true)
}
function saved(value:Plan) {
  editing.value=undefined
  plan.value=value
  action.value=''
  if(tab.value==='log') logs.refresh()
}
async function operate(memo:string) {
  const op=action.value
  const result=await post<Plan>(planDoc(plan.value!,op),{operator:operator.value,reason:memo})
  positions.value=[]
  batch.value=undefined
  saved(result)
  notify(result.name+' · '+result.stage_name)
}
function issued(value:Plan) {
  saved(value)
  positions.value=[]
  tab.value='progress'
}
</script>

<template>
  <Modal :title="plan?.name||'补货审议'" :subtitle="id+'　·　'+(plan?warehouseName(plan.warehouse_id)+'　'+plan.currency:'')" size="xl" drawer @close="$emit('close')">
    <template #extra>
      <button class="btn-icon" v-if="revise" aria-label="修改计划名称和额度" @click="rename"><Pencil :size="16"/></button>
      <button class="btn" :disabled="!plan" @click="planCsv(plan!)"><Download :size="15"/>导出</button>
    </template>
    <AsyncState :loading="loading&&!plan" :error="error" @retry="refresh">
      <div v-if="plan&&total" class="stack">
        <div class="row-between wrap">
          <div class="row-tight"><StateTag :terms="stages" :value="plan.stage"/><span>基准日 {{ plan.as_of }}</span></div>
          <span class="subtle">制单 {{ plan.author }}　{{ stamp(plan.created) }}<template v-if="plan.supervisor">　签发 {{ plan.supervisor }}</template></span>
        </div>
        <dl class="detail-grid three">
          <div><dt>选用 / 全部</dt><dd>{{ numeric(total.included) }} / {{ numeric(total.items) }}</dd></div>
          <div><dt>采购金额</dt><dd>{{ cost(total.purchase) }}</dd></div>
          <div><dt>调拨成本</dt><dd>{{ cost(total.transfer) }}</dd></div>
          <div><dt>采购额度</dt><dd>{{ cost(plan.ceiling) }}</dd></div>
          <div><dt>送审金额</dt><dd>{{ cost(plan.signed_amount) }}</dd></div>
          <div><dt>额度剩余</dt><dd :class="{warning:plan.remaining<0}">{{ cost(plan.remaining) }}</dd></div>
        </dl>
        <p class="scope-note" v-if="plan.reason">{{ plan.reason }}</p>
        <div class="tabs">
          <button :aria-pressed="tab==='lines'" @click="tab='lines'">补货清单</button>
          <button :aria-pressed="tab==='batches'" @click="tab='batches'">供货分组 {{ n }}</button>
          <button v-if="plan.movements.length" :aria-pressed="tab==='progress'" @click="tab='progress'">到货进度</button>
          <button :aria-pressed="tab==='log'" @click="tab='log'">处理记录</button>
        </div>
        <template v-if="tab==='lines'">
          <div class="row-tight wrap">
            <SearchInput class="grow" v-model="query" placeholder="货号、品名、部门或供应商"/>
            <select v-model="mode" aria-label="补货明细范围">
              <option value="">全部明细</option><option value="edit">手工调整</option>
              <option value="open">待下发</option><option value="ignore">本次不补</option>
            </select>
            <button v-if="batch" class="tag teal" @click="batch=undefined">供货分组 ×</button>
            <button v-if="positions.length" class="btn-link" @click="positions=[]">清空选择</button>
          </div>
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr>
                <th class="fit" v-if="dispatch"><input type="checkbox" :checked="all" :disabled="!release.length" aria-label="本页全部下发" @change="toggle"></th>
                <th>商品</th><th>供应 / 到货</th><th class="num">可用</th><th class="num">建议</th><th class="num">计划量</th>
                <th class="num">单价</th><th class="num">金额</th><th class="num">剩余</th><th v-if="revise" class="stick fit"></th>
              </tr></thead>
              <tbody><tr v-for="r in portion" :key="r.position">
                <td v-if="dispatch"><input type="checkbox" v-model="positions" :value="r.position" :disabled="!needs(r)" :aria-label="'下发'+r.sku"></td>
                <td><div class="main-item">{{ r.name }}</div><span class="aux mono">{{ r.sku }}</span>
                  <span class="subtle" v-if="r.edited">{{ r.explanation||'已修改' }}</span></td>
                <td>{{ party(r) }}<span class="aux">{{ r.source==='transfer'?'调入':'采购' }} · {{ r.expected }}</span></td>
                <td class="num">{{ qty(r.available_milli) }}</td><td class="num">{{ qty(r.suggested_milli) }}</td>
                <td class="num weight"><template v-if="r.selection==='include'">{{ qty(r.planned_milli) }} {{ r.unit }}</template><span v-else class="subtle">本次不补</span></td>
                <td class="num">{{ cost(r.price) }}</td><td class="num">{{ cost(r.amount) }}</td><td class="num">{{ qty(r.remaining_milli) }}</td>
                <td class="stick fit" v-if="revise"><button class="btn-link" @click="editing=r">调整</button></td>
              </tr></tbody>
            </table>
          </div>
          <Pager v-model="page" v-model:size="size" :total="count"/>
        </template>
        <template v-else-if="tab==='batches'">
          <p class="subtle">下发时将按供货方与预计到货日分单。</p>
          <div class="grid-wrap line"><table class="grid-table">
            <thead><tr><th>供应方</th><th>最早交期</th><th class="num">品项</th><th class="num">数量</th><th class="num">合计</th><th class="num">起订差额</th><th class="num">免运差额</th></tr></thead>
            <tbody><tr v-for="b in grouped" :key="b.key">
              <td><button class="btn-link" @click="view(b.details)">{{ b.name }}</button><span class="aux">{{ b.source==='transfer'?'调入':'采购' }}</span></td>
              <td>{{ b.expected }}</td><td class="num">{{ b.items }}</td><td class="num">{{ qty(b.quantity_milli) }}</td>
              <td class="num weight">{{ cost(b.total) }}</td><td class="num" :class="{warning:b.short_by}">{{ cost(b.short_by) }}</td>
              <td class="num">{{ cost(b.freight_by) }}</td>
            </tr></tbody>
          </table></div>
          <Pager v-model="batchPage" v-model:size="batchSize" :total="n"/>
        </template>
        <PlanProgress v-else-if="tab==='progress'" :plan="plan" :key="plan.movements.length" @open="$emit('open',$event)" @changed="refresh"/>
        <AsyncState v-else :error="logs.error.value" :loading="logs.loading.value" @retry="logs.refresh">
          <div class="grid-wrap line"><table class="grid-table">
            <thead><tr><th>时间</th><th>操作人</th><th>处理</th><th>明细行</th><th>备注</th></tr></thead>
            <tbody><tr v-for="r in records" :key="r.seq">
              <td>{{ stamp(r.stamp) }}</td><td>{{ r.operator }}</td><td>{{ events[r.action]||r.action }}</td>
              <td>{{ r.position||'—' }}</td><td>{{ r.note||'—' }}</td>
            </tr></tbody>
          </table></div>
          <Pager v-model="logPage" v-model:size="logSize" :total="eventsCount"/>
        </AsyncState>
        <PlanEdit v-if="editing" :row="editing" :plan="plan" @saved="saved" @close="editing=undefined"/>
        <PlanIssue v-if="action==='issue'" :plan="plan" :positions="positions" @issued="issued" @close="action=''"/>
        <Modal v-if="action==='edit'" title="计划名称和额度" submit="保存" size="sm" :pending="working" :error="reason" @submit="apply" @close="action=''">
          <div class="stack">
            <label class="field">计划名称<input v-model.trim="name" required autofocus></label>
            <label class="field">采购额度 · {{ plan.currency }}<input v-model="ceiling" type="number" min="0" :step="amountStep(plan.currency)" placeholder="不设额度"></label>
          </div>
        </Modal>
        <Ask v-if="actions[action]" :title="actions[action]" :subtitle="plan.name" :submit="'确认'+actions[action]" :operation="operate"
          :danger="action==='cancel'" :memo="['return','cancel'].includes(action)?'处理原因':undefined" @close="action=''">
          <p v-if="action==='refresh'">沿用基准日和筛选条件，更新可用数量和建议量，保留手工调整。</p>
          <p v-else>当前选用 {{ total.included }} 项，采购金额 {{ cost(total.purchase) }} {{ plan.currency }}，调拨成本 {{ cost(total.transfer) }}。</p>
        </Ask>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="revise||stage==='approved'" class="btn-link warning" @click="action='cancel'">撤回计划</button>
      <span class="grow"/>
      <button class="btn" v-if="stage==='draft'" @click="action='refresh'">重算建议</button>
      <button class="btn" v-if="['submitted','approved'].includes(stage)" @click="action='return'">退回修改</button>
      <button class="btn-primary" v-if="stage==='draft'" :disabled="!total?.included" @click="action='submit'">提交审核</button>
      <button class="btn-primary" v-if="stage==='submitted'" @click="action='approve'">主管签发</button>
      <button class="btn-primary" v-if="dispatch" @click="action='issue'"><Send :size="15"/>{{ positions.length?'下发选中 '+positions.length+' 行':'下发剩余明细' }}</button>
      <button class="btn" v-if="!revise&&!dispatch" @click="$emit('close')">关闭计划</button>
    </template>
  </Modal>
</template>
