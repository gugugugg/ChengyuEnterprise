<script setup lang="ts">
import { reactive, ref } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import { shortName,issue } from '@/core/district'
import { today } from '@/core/station'
import { shiftDays } from '@/core/format'
import { amount,step,unitName,type Coaching,type Plan,type Options } from '@/core/targets'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{plan:Plan;task:{store:string;ref:string;metric:string};dictionary:Options}>()
const emit=defineEmits<{close:[];saved:[id:string]}>()
const {store,ref:item,metric}=props.task
const type=ref('改善')
const owner=ref('')
const due=ref(shiftDays(today.value,1))
const {working,perform,reason}=useAction()
const actions=reactive<{task:string;assignee:string;due:string;goal:string;note:string}[]>([])
function add(){
  actions.push({task:'',assignee:'',due:'',goal:'',note:''})
}
add()
function save(){
  perform(async()=>{
    const instructions=actions.map(r=>({
      task:r.task,assignee:r.assignee||undefined,due:r.due||due.value,note:r.note,
      goal:r.goal===''?undefined:amount(r.goal,metric,props.plan.currency),
    }))
    const record=await issue<Coaching>('targets/'+props.plan.id+'/reviews',{
      branch:store,ref:item,owner:owner.value,due:due.value,type:type.value,actions:instructions,
    })
    notify('跟踪意见已登记',record.id)
    emit('saved',record.id)
  },true)
}
</script>

<template>
  <Modal title="晨会跟进" :subtitle="shortName(store)+' · '+item+' · '+plan.name" size="lg" submit="登记意见"
    :pending="working" :error="reason" @close="emit('close')" @submit="save">
    <div class="stack">
      <div class="form-grid three">
        <label class="field"><span>事项</span><select v-model="type">
          <option>改善</option><option>复核</option><option>推广</option><option>现场辅导</option>
        </select></label>
        <label class="field"><span>负责人员</span><input v-model.trim="owner" placeholder="默认由门店经理负责"></label>
        <label class="field"><span>跟进截止日</span><input type="date" v-model="due" required></label>
      </div>
      <p class="subtle">登记时保留当前营业时点的{{dictionary.metrics[metric]}}，签回时展示前后变化。</p>
      <article class="surface pad stack" v-for="(r,i) in actions" :key="i">
        <div class="actions">
          <label class="field grow"><span>任务 {{i+1}}</span><input v-model.trim="r.task" required placeholder="填写现场要完成的具体事项"></label>
          <button type="button" class="btn-icon" :aria-label="'删除任务 '+(i+1)" :disabled="actions.length===1" @click="actions.splice(i,1)"><X :size="16"/></button>
        </div>
        <div class="form-grid three">
          <label class="field"><span>执行人</span><input v-model.trim="r.assignee" placeholder="同负责人员"></label>
          <label class="field"><span>完成日期</span><input type="date" v-model="r.due"><small>留空按跟进截止日</small></label>
          <label class="field"><span>预期值 · {{unitName(metric,plan.currency)}}</span>
            <input type="number" v-model="r.goal" :step="step(metric,plan.currency)">
          </label>
        </div>
        <input v-model.trim="r.note" aria-label="执行要求" placeholder="执行要求">
      </article>
      <div><button type="button" class="btn" @click="add"><Plus :size="16"/>追加任务</button></div>
    </div>
  </Modal>
</template>
