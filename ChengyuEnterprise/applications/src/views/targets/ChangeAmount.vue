<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { shortName,issue } from '@/core/district'
import { notify,useAction } from '@/core/notices'
import { numeric } from '@/core/format'
import { reportNumber } from '@/core/reports'
import { today } from '@/core/station'
import { amount,display,step,unitName,type Daily,type Options,type Plan } from '@/core/targets'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{
  plan:Plan;dictionary:Options;mode:'revise'|'distribute'|'edit'|'transfer';line?:Daily
}>()
const emit=defineEmits<{close:[];done:[id:string]}>()
const {plan,line,mode}=props
const effective=ref(today.value<plan.starts?plan.starts:today.value>plan.ends?plan.ends:today.value)
const method=ref('')
const terms=plan.terms.items
const adjustments=reactive(Object.fromEntries(terms.map(r=>[r.ref,display(r.amount,r.metric,plan.currency)])))
const value=ref(mode==='edit'&&line?display(line.amount,line.metric,plan.currency):'')
const destination=reactive({store:line?.store||'',day:line?.day||''})
const fixed=ref(true)
const memo=ref(line?.memo||'')
const titles={revise:'拟订修订案',distribute:'重新分配',edit:'调整日目标',transfer:'营业日调剂'}
const scope=computed(()=>terms.find(r=>r.ref===line?.ref))
const {perform,reason,working}=useAction()

function detail(r:Daily){
  const n=amount(value.value,r.metric,plan.currency)
  const original={store:r.store,day:r.day}
  if(mode==='edit'){
    return {edits:[{...original,ref:r.ref,amount:n,fixed:fixed.value,memo:memo.value}]}
  }
  return {source:original,destination,ref:r.ref,amount:n,reason:memo.value}
}
function change(){
  const fields=terms.map(t=>[t.ref,amount(adjustments[t.ref],t.metric,plan.currency)])
  const totals={adjustments:Object.fromEntries(fields)}
  if(mode==='distribute')return totals
  return {...totals,effective:effective.value,...(method.value?{method:method.value}:{})}
}
function save(){
  perform(async()=>{
    const result=await issue<Plan>('targets/'+plan.id+'/'+mode,line?detail(line):change())
    notify(mode==='revise'?'已拟订修订案':'已更新计划',result.id)
    emit('done',result.id)
  },true)
}
</script>

<template>
  <Modal :title="titles[mode]" :subtitle="plan.name+' · '+plan.currency" :size="line?'md':'lg'"
    :submit="mode==='revise'?'生成修订草案':'确认调整'" :pending="working" :error="reason" @close="emit('close')" @submit="save">
    <div v-if="line" class="stack">
      <div class="attention-line">{{shortName(line.store)}} · {{line.day}} · {{line.ref}}　
        当前 {{reportNumber(line.amount,line.metric,plan.currency)}} {{unitName(line.metric,plan.currency)}}
      </div>
      <dl class="stub-list">
        <dt>当日营业</dt><dd>{{line.opens}} – {{line.closes}} · {{line.minutes}} 分钟</dd>
        <dt>分配基数</dt><dd>{{numeric(line.basis)}}</dd>
        <dt>原分配量</dt><dd>{{reportNumber(line.original,line.metric,plan.currency)}}</dd>
        <dt>营业说明</dt><dd>{{line.changes.join('、')||'常规'}}</dd>
      </dl>
      <div v-if="mode==='transfer'" class="form-grid">
        <label class="field"><span>调入门店</span>
          <select v-model="destination.store">
            <option v-for="code in scope?.stores" :key="code" :value="code">{{shortName(code)}}</option>
          </select>
        </label>
        <label class="field"><span>调入日</span>
          <input type="date" required v-model="destination.day" :min="scope?.since" :max="scope?.through">
        </label>
      </div>
      <label class="field"><span>{{mode==='edit'?'调整后金额或数量':'调出额'}} · {{unitName(line.metric,plan.currency)}}</span>
        <input type="number" required autofocus :step="step(line.metric,plan.currency)" v-model="value">
      </label>
      <label class="row-tight" v-if="mode==='edit'"><input type="checkbox" v-model="fixed">重新分配时保留当日额度</label>
      <label class="field"><span>调整原因</span><textarea v-model.trim="memo" rows="2"/></label>
    </div>
    <div v-else class="stack">
      <div v-if="mode==='revise'" class="form-grid">
        <label class="field"><span>修订生效日</span>
          <input type="date" required v-model="effective" :min="plan.starts" :max="plan.ends">
        </label>
        <label class="field"><span>分配依据</span>
          <select v-model="method">
            <option value="">沿用原计划</option>
            <option v-for="(text,k) in dictionary.methods" :key="k" :value="k">{{text}}</option>
          </select>
        </label>
      </div>
      <p class="subtle">{{mode==='revise'?'修订前的日期与固定日保持原分配量。修订案签发后原计划停用。':'固定日保留原额度，其余日期按各自的分配依据重算。'}}</p>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr><th>目标行</th><th>指标</th><th>分配依据</th><th class="num">原计划</th><th class="num">调整后</th></tr></thead>
          <tbody><tr v-for="r in terms" :key="r.ref">
            <td>{{r.ref}}</td>
            <td>{{dictionary.metrics[r.metric]}}<p class="subtle">{{unitName(r.metric,plan.currency)}}</p></td>
            <td>{{dictionary.methods[r.method]}}</td><td class="num">{{reportNumber(r.amount,r.metric,plan.currency)}}</td>
            <td class="num"><input class="number-input" type="number" required :aria-label="r.ref+'调整后'" :step="step(r.metric,plan.currency)" v-model="adjustments[r.ref]"></td>
          </tr></tbody>
        </table>
      </div>
    </div>
  </Modal>
</template>
