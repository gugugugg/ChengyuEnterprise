<script setup lang="ts">
import { reactive,ref } from 'vue'
import { CalendarDays } from 'lucide-vue-next'
import { workQuery,workPost,useWork,cycles,week,jobStates } from '@/core/work'
import { useList,useRead } from '@/core/lists'
import { doc } from '@/core/rpc'
import { stamp,numeric } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import { today } from '@/core/station'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'

interface Plan {
  id:string
  title:string
  kind:string
  active:number
  operator:string
  repeat_mode:string
  repeat_value:string
  first_at:string
  next_tick?:string
  last_tick?:string
  begin_date:string
  end_date?:string
  zone:string
  lane:string
  issued:number
  weekdays:number[]
  catch_up:string
  recent:{due:string;task?:string;status?:string;result:string;dispatched:string}[]
}
interface Day {
  date:string
  weekday:number
  working:boolean
  info?:{title:string;opens:string;shuts:string;operator:string}
}
const catchUp:Record<string,string>={latest:'最近一次',today:'仅当日',all:'全部补发'}
const {job,laneName}=useWork()
const repeat=ref('')
const active=ref('')
const showing=ref(false)
const month=ref(today.value.slice(0,7))
const key=ref('')
const editing=ref(false)
const date=reactive({date:'',working:true,opens:'',shuts:'',title:''})
const plans=useList<Plan>('work/schedules',()=>({
  ...workQuery(),repeat_mode:repeat.value||undefined,active:active.value||undefined,
}))
const {data:plan,loading,error,refresh}=useRead<Plan>(()=>doc('work/schedules',key.value),workQuery,()=>!!key.value)
const calendar=useRead<{business_days:number;days:Day[]}>('work/calendar',()=>({...workQuery(),month:month.value}),()=>showing.value&&!!month.value)
const {working,perform,reason}=useAction()
function change() {
  perform(async()=>{
    const result=await workPost<Plan>(doc('work/schedules',key.value,'activate'),{active:!plan.value!.active})
    notify(result.active?'计划已启用':'计划已暂停',result.title)
    refresh()
    plans.refresh()
  })
}
function dispatch() {
  perform(async()=>{
    const result=await workPost<{count:number}>(doc('work/schedules',key.value,'dispatch'))
    notify('已补发 '+result.count+' 项到期任务')
    refresh()
    plans.refresh()
  })
}
function choose(row:Day) {
  date.date=row.date
  date.working=row.working
  date.opens=row.info?.opens||'08:00'
  date.shuts=row.info?.shuts||'22:00'
  date.title=row.info?.title||''
  editing.value=true
  reason.value=''
}
function save() {
  perform(async()=>{
    await workPost('work/calendar',{
      ...date,opens:date.working?date.opens:undefined,shuts:date.working?date.shuts:undefined,
    })
    notify('营业日历已保存',date.date)
    editing.value=false
    calendar.refresh()
  },true)
}
</script>

<template>
  <div class="tools">
    <select aria-label="周期" v-model="repeat"><option value="">全部周期</option>
      <option v-for="(v,k) in cycles" :key="k" :value="k">{{ v }}</option>
    </select>
    <select aria-label="计划状态" v-model="active"><option value="">全部计划</option><option value="1">启用中</option><option value="0">未启用</option></select>
    <span class="grow"/><button class="btn" @click="showing=true"><CalendarDays :size="16"/>营业日历</button>
  </div>
  <RecordSet :source="plans" v-slot="{items}" label="尚无符合条件的周期计划">
    <table class="grid-table">
      <thead><tr><th>名称 / 编号</th><th>周期</th><th>通道</th><th>下次派发（计划时区）</th><th>已派发</th><th>状态</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td>{{ r.title }}<div><DocRef :code="r.id" link @open="key=r.id"/></div></td>
        <td>{{ cycles[r.repeat_mode] }} · {{ r.first_at }}</td><td>{{ laneName(r.lane) }}</td>
        <td>{{ stamp(r.next_tick) }}<span class="aux">{{ r.zone }}</span></td><td>{{ numeric(r.issued) }}</td>
        <td><span class="tag" :class="{green:r.active}">{{ r.active?'已启用':r.next_tick?'暂停中':'已结束' }}</span></td>
        <td><button class="btn-link" @click="key=r.id">管理</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="key" :title="plan?.title||'任务计划'" :subtitle="key" size="lg" @close="key=''">
    <AsyncState :loading="loading&&!plan" :error="error" @retry="refresh">
      <div v-if="plan" class="stack-wide">
        <dl class="detail-grid three">
          <div><dt>执行范围</dt><dd>{{ plan.begin_date }} 至 {{ plan.end_date||'长期' }}</dd></div>
          <div><dt>周期</dt><dd>{{ cycles[plan.repeat_mode] }}　{{ plan.first_at }}</dd></div>
          <div><dt>时区</dt><dd>{{ plan.zone }}</dd></div>
          <div><dt>间隔</dt><dd>{{ plan.repeat_mode==='week'?plan.weekdays.map(i=>'周'+week[i-1]).join('、')||'按起始日':plan.repeat_value }}</dd></div>
          <div><dt>补发</dt><dd>{{ catchUp[plan.catch_up] }}</dd></div>
          <div><dt>排班人</dt><dd>{{ plan.operator }}</dd></div>
          <div><dt>上一次派发</dt><dd>{{ stamp(plan.last_tick) }}</dd></div>
          <div><dt>下一次派发</dt><dd>{{ stamp(plan.next_tick) }}</dd></div>
          <div><dt>状态</dt><dd>{{ plan.active?'已启用':plan.next_tick?'暂停中':'已结束' }}</dd></div>
        </dl>
        <div class="stack-tight" v-if="plan.recent.length">
          <h3>派发记录</h3>
          <div class="grid-wrap line">
            <table class="grid-table">
              <thead><tr><th>计划时间</th><th>处理时间</th><th>作业编号</th><th>状态</th></tr></thead>
              <tbody><tr v-for="t in plan.recent" :key="t.due">
                <td>{{ stamp(t.due) }}</td><td>{{ stamp(t.dispatched) }}</td>
                <td><DocRef v-if="t.task" :code="t.task" link @open="job(t.task!)"/><span v-else>已跳过</span></td>
                <td><StateTag :value="t.status" :terms="jobStates"/></td>
              </tr></tbody>
            </table>
          </div>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="plan?.active" class="btn" :disabled="working" @click="dispatch">补发到期任务</button>
      <button v-if="plan?.next_tick" class="btn" :disabled="working" @click="change">{{ plan.active?'暂停计划':'启用计划' }}</button>
      <button class="btn-primary" @click="key=''">完成</button>
    </template>
  </Modal>
  <Modal v-if="showing" title="营业日历" size="lg" @close="showing=false">
    <div class="stack">
      <div class="row-between wrap">
        <input type="month" v-model="month" aria-label="月份">
        <span v-if="calendar.data.value">本月 {{ calendar.data.value.business_days }} 个营业日</span>
      </div>
      <AsyncState :loading="calendar.loading.value" :error="calendar.error.value" @retry="calendar.refresh()">
        <div class="month-grid" v-if="calendar.data.value">
          <span v-for="label in week" :key="label">{{ label }}</span>
          <button v-for="(d,i) in calendar.data.value.days" :key="d.date" :style="{gridColumn:i?undefined:d.weekday}"
            :class="{rest:!d.working,today:d.date===today}" :aria-label="d.date" @click="choose(d)">
            <strong>{{ i+1 }}</strong><small>{{ d.info?.title||(d.working?'':'休') }}</small>
          </button>
        </div>
      </AsyncState>
    </div>
    <Modal v-if="editing" title="调整营业安排" :subtitle="date.date" size="sm" submit="保存" :error="reason" :pending="working" @submit="save" @close="editing=false">
      <div class="form-grid">
        <label class="field-inline span-all"><input type="checkbox" v-model="date.working">营业日</label>
        <template v-if="date.working">
          <label class="field">开店<input type="time" v-model="date.opens" required></label>
          <label class="field">闭店<input type="time" v-model="date.shuts" required></label>
        </template>
        <label class="field span-all">说明<input v-model.trim="date.title" placeholder="节日、促销或盘点安排"></label>
      </div>
    </Modal>
  </Modal>
</template>

<style scoped>
.month-grid { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:5px }
.month-grid>span { color:var(--quiet); text-align:center; padding:7px }
.month-grid button { padding:10px; border:1px solid var(--line); border-radius:6px; text-align:left; min-height:68px; display:flex; flex-direction:column; gap:5px }
.month-grid button:hover { border-color:var(--sea) }
.month-grid .rest { background:var(--light); color:var(--quiet) }
.month-grid .today { background:var(--foam); border-color:var(--sea) }
.month-grid small { font-size:12px; color:var(--sea); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:100% }
@media(max-width:580px){.month-grid button {padding:5px; min-height:53px}.month-grid {gap:3px}}
</style>
