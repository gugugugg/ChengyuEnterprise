<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { verdicts, columns, type BookRow, type IssueRow, type Sheet } from '@/core/register'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { useJump } from '@/core/params'
import { stamp } from '@/core/format'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import SlipData from '@/shared/SlipData.vue'
import FieldEdit from './FieldEdit.vue'
import ChangeList from './ChangeList.vue'

const props=defineProps<{path:string;row?:BookRow;line:number;status:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const jump=useJump()
const query=computed(()=>props.path+'/review/'+props.line)
const {data,loading,error,refresh}=useRead<IssueRow>(query,current(),()=>!props.row)
const {working,perform,reason}=useAction()
const memo=ref('')
const action=ref('')
const target=ref<number>()
const fields=ref<Sheet>({})
const prompt=computed(()=>{
  if(props.row)return props.status==='draft'?'保存勘误':''
  return props.status==='checking'?'签署意见':''
})
const usingTarget=computed(()=>['amend','join'].includes(action.value))
const changing=computed(()=>!!props.row||['amend','new','join'].includes(action.value))
const initial=computed(()=>props.row?.body||data.value?.proposal)
const title=computed(()=>(props.row?.title||data.value?.source_title||'交接资料')+' · 第 '+props.line+' 行')
function execute() {
  perform(async()=>{
    if(props.row){
      await issue(props.path+'/correct',{line:props.line,fields:fields.value,memo:memo.value})
    }else{
      await issue(query.value,{
        action:action.value,object_id:usingTarget.value?target.value||data.value?.destination:undefined,
        correction:changing.value?fields.value:undefined,memo:memo.value,
      })
    }
    notify('已登记第 '+props.line+' 行',memo.value)
    emit('changed')
  },true)
}
</script>

<template>
  <Modal :title="title" :subtitle="row?.source_no||data?.source_no" :submit="prompt" size="lg"
    :disabled="row?!Object.keys(fields).length:!action" :pending="working" :error="reason" @close="emit('close')" @submit="execute">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="initial" class="stack">
        <template v-if="data">
          <div class="row-between wrap">
            <div class="row-tight">
              <StateTag :value="data.outcome" :terms="verdicts"/>
              <span>归档依据　{{data.ref_key||'无'}}</span>
            </div>
            <button class="btn-link" type="button" v-if="data.registered"
              @click="jump.move('/hq/master',{id:data.registered.object_id,family:data.registered.family})">
              {{data.registered.local_no}} · 第 {{data.registered.revision}} 版
            </button>
          </div>
          <ChangeList v-if="data.registered" :changes="data.changes"/>
          <div class="surface" v-if="data.related.length">
            <div class="section-heading"><h3>可能同档</h3></div>
            <div class="grid-wrap"><table class="grid-table small">
              <thead><tr><th>中心号</th><th>本店编号</th><th>登记名</th><th>归档依据</th><th>版次</th><th></th></tr></thead>
              <tbody>
                <tr v-for="r in data.related" :key="r.object_id">
                  <td>{{r.object_id}}</td><td>{{r.local_no}}</td><td>{{r.title}}</td><td>{{r.ref_key}}</td><td>{{r.revision}}</td>
                  <td><button v-if="prompt" type="button" class="btn-link" @click="target=r.object_id;action='join'">选为并号档</button></td>
                </tr>
              </tbody>
            </table></div>
          </div>
          <details class="record"><summary>交接行原值</summary><SlipData :data="data.body" :fields="columns"/></details>
          <details class="record" v-if="data.registered"><summary>中心在用档</summary><SlipData :data="data.registered.body" :fields="columns"/></details>
          <div v-if="data.opinions.length" class="stack">
            <h3>复核记录</h3>
            <p v-for="op in data.opinions" :key="op.no">{{stamp(op.discussed)}}　{{op.operator}}　{{verdicts[op.action_name]?.[0]}}　{{op.memo}}</p>
          </div>
        </template>
        <details v-if="row?.source_sheet" class="record" open><summary>移交表原文</summary><SlipData :data="row.source_sheet"/></details>
        <details class="record" :open="!data?.registered">
          <summary>{{row?'登记资料':'核发提案'}}</summary>
          <SlipData :data="initial" :fields="columns"/>
        </details>
        <template v-if="prompt">
          <div v-if="!row" class="form-grid">
            <label class="field"><span>复核结论</span><select v-model="action" required>
              <option value="">请选择</option>
              <option v-for="k in ['new','join','amend','skip','check']" :key="k" :value="k">{{verdicts[k][0]}}</option>
            </select></label>
            <label v-if="usingTarget" class="field"><span>目标档中心号</span>
              <input type="number" v-model.number="target" :placeholder="String(data?.destination||'')" :required="!data?.destination">
            </label>
          </div>
          <FieldEdit v-if="changing" :body="initial" v-model="fields"/>
          <label class="field"><span>{{row?'更正依据':'复核意见'}}</span><textarea v-model.trim="memo" rows="2" required></textarea></label>
        </template>
      </div>
    </AsyncState>
  </Modal>
</template>
