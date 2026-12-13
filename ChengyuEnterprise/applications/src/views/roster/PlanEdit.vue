<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { currency } from '@/core/station'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { money, shiftDays, timeOf } from '@/core/format'
import { duration, type Plan, type Pattern, type Duty, type Availability, type Audit } from '@/core/roster'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import People from './People.vue'

const props=defineProps<{doc:Plan;action:string;item?:Duty}>()
const emit=defineEmits<{save:[];copy:[string];close:[]}>()
const {reason,working,perform}=useAction()
const labels:Record<string,string>={
  duties:'加排班次',submit:'上报班表',publish:'签发班表',return:'退回班表',close:'结束排班',copy:'沿用班表',
  assign:'调整人选',cancel:'撤掉班次',fill:'自动排人',
}
const name=computed(()=>labels[props.action])
const path='roster/plans/'+props.doc.id
const dutyPath='roster/duties/'+props.item?.id
const {data:patterns}=useRead<Pattern[]>('roster/patterns',current(),()=>props.action==='duties')
const {data:verdict,error:reviewError}=useRead<Audit>(path+'/review',current(),()=>['publish','submit'].includes(props.action))
const choices=useRead<{options:Availability[]}>(dutyPath+'/choices',current(),()=>props.action==='assign')
const day=ref(props.action==='copy'?shiftDays(props.doc.ends,1):props.doc.begins)
const code=ref('A')
const selected=computed(()=>patterns.value?.find(p=>p.code===code.value))
const worker=ref(props.item?.staff||'')
const pinned=ref(true)
const note=ref('')
function save(){
  perform(async()=>{
    const spec={day:day.value,pattern:code.value,from:day.value,staff:worker.value||undefined,
      reason:note.value,locked:!!worker.value&&pinned.value}
    const base=props.item?dutyPath:path
    const result=await issue<{id:string}>(base+'/'+props.action,spec)
    notify('已办理'+name.value,props.doc.name)
    if(props.action==='copy')emit('copy',result.id)
    else emit('save')
  },true)
}
</script>

<template>
  <Modal :title="name" :subtitle="doc.name" :size="action==='assign'?'lg':'md'" submit="确认办理"
    :error="reason||reviewError" :pending="working" @close="emit('close')" @submit="save">
    <div class="stack">
      <template v-if="item">
        <p>{{item.day}}　{{item.title}}　{{timeOf(item.starts)}} – {{timeOf(item.ends)}}　{{item.staff_name||'待补'}}</p>
      </template>
      <div class="form-grid" v-if="action==='duties'">
        <label class="field"><span>营业日</span>
          <input type="date" v-model="day" required :min="doc.begins" :max="doc.ends">
        </label>
        <label class="field"><span>班型</span>
          <select v-model="code" required>
            <option v-for="r in patterns" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}</option>
          </select>
        </label>
        <p class="subtle span-all" v-if="selected">
          {{selected.role}}　{{selected.area}}　{{selected.starts}} – {{selected.ends}}　{{selected.skills.join('、')}}
        </p>
        <label class="field span-all"><span>指定人选</span><People v-model="worker" empty="留待排人"/></label>
      </div>
      <label v-if="action==='copy'" class="field"><span>新班表首日</span><input type="date" required v-model="day"></label>
      <p v-if="action==='fill'">按当前岗位要求、工作日和已选人手分配其余班次。已锁定班次保留。</p>
      <template v-if="action==='assign'">
        <AsyncState :loading="choices.loading.value" :error="choices.error.value" @retry="choices.refresh">
          <div class="grid-wrap surface">
            <table class="grid-table small">
              <thead><tr><th>工号</th><th>人选</th><th>日工时</th><th>周工时</th><th>成本</th><th>条件</th></tr></thead>
              <tbody><tr v-for="p in choices.data.value?.options" :key="p.staff">
                <td><label class="row-tight"><input type="radio" v-model="worker" :value="p.staff">{{p.staff}}</label></td>
                <td>{{p.name}} · {{p.grade}}</td><td>{{duration(p.day_minutes)}}</td><td>{{duration(p.week_minutes)}}</td>
                <td>{{money(p.cost,currency)}}</td><td>{{p.messages.join('、')||'符合'}}</td>
              </tr></tbody>
            </table>
          </div>
        </AsyncState>
        <label class="row-tight"><input type="radio" v-model="worker" value="">撤下现有人选</label>
        <label class="row-tight"><input type="checkbox" v-model="pinned">锁定指定人选</label>
      </template>
      <div class="stack" v-if="verdict">
        <p>本班表用工成本 {{money(verdict.total,currency,true)}}　预算 {{money(doc.target,currency,true)}}</p>
        <p>空岗 {{verdict.vacancies.length}}　例外 {{verdict.exceptions.length}}　{{verdict.over_budget?'超预算':''}}</p>
        <p class="subtle" v-if="doc.note">{{doc.note}}</p>
      </div>
      <label class="field" v-if="['assign','cancel','return','submit','close'].includes(action)">
        <span>办理说明</span><textarea v-model.trim="note" rows="2" :required="action==='return'"/>
      </label>
    </div>
  </Modal>
</template>
