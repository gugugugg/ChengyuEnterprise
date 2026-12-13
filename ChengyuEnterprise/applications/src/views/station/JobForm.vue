<script setup lang="ts">
import { computed,reactive,ref,watch } from 'vue'
import { ArrowUp,Plus,Trash2 } from 'lucide-vue-next'
import { workPost,useWork,jobStore,cycles,week } from '@/core/work'
import { workstation,today } from '@/core/station'
import { amountStep,shiftDays,stamp,toMinor,money } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import { productAt } from '@/core/catalog'
import Modal from '@/shared/Modal.vue'
import PlanFields from './PlanFields.vue'

const props=defineProps<{mode:string}>()
const emit=defineEmits<{submitted:[mode:string];close:[]}>()
const {types,lanes,laneName}=useWork()
const scheduled=props.mode==='plan'
const batching=props.mode==='batch'
const kind=ref(workstation.role==='warehouse'?'stock_check':'store_summary')
const card=computed(()=>types.value!.find(row=>row.kind===kind.value)!)
const lane=ref('')
const title=ref('')
const priority=ref(4)
const callback=ref('')
const outputName=ref('')
const due=ref('')
const parent=ref('')
const tip=ref('')
const sign=ref(false)
const publish=ref(true)
const day=ref('')
const begin=ref('')
const end=ref('')
const sku=ref('')
const taskLimit=ref(50)
const alertsOnly=ref(false)
const channel=ref('card')
const syncDirection=ref('both')
const total=ref('')
const account=ref('')
const details=ref('')
const methods:Record<string,string>={card:'银行卡',wallet:'移动支付'}
const priced=ref<{sku:string;price:number;name:string}[]>([])
const hints:Record<string,string>={
  scale_download:'按门店生效价更新电子秤上的快捷键。',
  label_run:'读取未打印价签并送至本店小票机。',
  paper_queue:'继续处理等待中的小票打印任务。',
  sync:'在指定通道执行一次门店联机交换。',
  points_expire:'对截至执行日已到期的会员积分办理核销。',
  reserve_expire:'清理到期预留并释放库存。',
  online_close:'处理超时未付款的线上订单。',
  online_notice:'按待发送队列办理线上通知。',
  network_upload:'将待送的门店收银簿递交区域中心。',
  inventory_publish:'按当前实存量更新本店库存抄送基准。',
  price_receive:'接收并处理总部下发的门店价令。',
  counter_post:'结算当日指定渠道交易，并向财务提交对账批次。',
  statement_close:'按营业日执行门店日结，记录日结单。',
  price_change:'执行后依次写入本次批复的商品调价单。',
}
const byPeriod=computed(()=>['store_summary','ledger_extract','order_export','daybook','credit_report','cash_pouch','bulk_receipt'].includes(kind.value))
const byDay=computed(()=>['price_list','tax_breakdown','branch_prices','online_report','counter_post','statement_close','price_change'].includes(kind.value))
const bySku=computed(()=>['stock_check','price_list','tax_breakdown'].includes(kind.value))
const hasLimit=computed(()=>['label_run','member_cards','paper_queue','order_export'].includes(kind.value))
const needPrices=computed(()=>kind.value==='price_change'&&!priced.value.length)
const {perform,working,reason}=useAction()
const plan=reactive({
  begin_date:shiftDays(today.value,1),first_at:'08:00',end_date:'',repeat_mode:'day',repeat_value:1,
  weekdays:[] as number[],catch_up:'latest',active:true,zone:jobStore.value.zone,
})
const slots=ref<{local:string;branch:string;day:string;working:boolean}[]>([])
watch([plan,kind],()=>{slots.value=[]})
watch(card,r=>{
  title.value=r.title
  priority.value=r.priority
  lane.value=r.lane
  outputName.value=r.document
  sign.value=false
  publish.value=true
  day.value=''
  begin.value=''
  end.value=''
  sku.value=''
  priced.value=[]
  reason.value=''
},{immediate:true})
function parameters() {
  const values:Record<string,unknown>={}
  if(card.value.document) {
    if(sign.value) values.review='sign'
    values.publish=publish.value
  }
  if(workstation.role==='warehouse') values.warehouse_id=workstation.selectedDepot
  if(byPeriod.value) {
    if(begin.value) values.from=begin.value
    if(end.value) values.to=end.value
  }
  if(byDay.value&&day.value) {
    values.date=day.value
    if(kind.value==='price_change') values.effective=day.value
  }
  if(bySku.value&&sku.value) values.sku=sku.value
  if(hasLimit.value) values.limit=taskLimit.value
  if(kind.value==='stock_check') values.alerts_only=alertsOnly.value
  if(kind.value==='counter_post') values.method=channel.value
  if(kind.value==='sync') values.direction=syncDirection.value
  if(kind.value==='ledger_extract'&&account.value) values.account=account.value
  if(kind.value==='price_change') {
    values.items=priced.value.map(r=>({sku:r.sku,price:r.price}))
    values.reason=details.value||title.value
  }
  return values
}
function packet() {
  return {
    kind:kind.value,title:title.value,lane:lane.value,priority:priority.value,
    params:parameters(),note:tip.value,output_name:outputName.value||undefined,
    due_at:due.value||undefined,after:parent.value?[parent.value]:undefined,callback:callback.value||undefined,
  }
}
const group=ref<ReturnType<typeof packet>[]>([])
const label=ref('')
const rule=ref('sequence')
function stage() {
  group.value.push(packet())
  notify('已加入批次',title.value)
}
function moveUp(i:number) {
  const [item]=group.value.splice(i,1)
  group.value.splice(i-1,0,item)
}
function addPrice() {
  perform(async()=>{
    const item=await productAt(sku.value,jobStore.value.id)
    priced.value.push({sku:item.sku,price:toMinor(total.value,jobStore.value.currency),name:item.name})
    sku.value=''
    total.value=''
  },true)
}
function repeat() {
  return {...packet(),...plan,end_date:plan.end_date||undefined}
}
function preview() {
  perform(async()=>{
    const result=await workPost<{items:typeof slots.value}>('work/schedules/preview',{...repeat(),count:6})
    slots.value=result.items
  },true)
}
function submit() {
  perform(async()=>{
    const result=scheduled?await workPost<{id:string}>('work/schedules',repeat()):
      batching?await workPost<{id:string}>('work/batches',{title:label.value,rule:rule.value,tasks:group.value}):
        await workPost<{id:string}>('tasks',packet())
    notify(scheduled?'周期计划已登记':batching?'批次已提交':'任务已提交',result.id)
    emit('submitted',props.mode)
  },true)
}
</script>

<template>
  <Modal :title="scheduled?'新建周期计划':batching?'编制作业批次':'新建任务'" :subtitle="jobStore.name"
    :size="scheduled||batching?'lg':'md'" :submit="scheduled?'登记计划':batching?'提交批次':'提交任务'"
    :pending="working" :error="reason" :disabled="batching?!group.length||!label:needPrices"
    @submit="submit" @close="emit('close')">
    <div class="stack-wide">
      <div v-if="batching" class="stack">
        <div class="form-grid">
          <label class="field">批次名称<input v-model.trim="label" required autofocus></label>
          <label class="field">编排方式<select v-model="rule" aria-label="编排方式">
            <option value="sequence">按顺序执行</option><option value="all">并行，等待全部完成</option><option value="first">首个完成即回报</option>
          </select></label>
        </div>
        <div v-if="group.length" class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>顺序</th><th>任务</th><th>通道</th><th>优先级</th><th></th></tr></thead>
            <tbody><tr v-for="(j,i) in group" :key="i">
              <td>{{ i+1 }}</td><td>{{ j.title }}</td><td>{{ laneName(j.lane) }}</td><td>{{ j.priority }}</td>
              <td><div class="row-buttons"><button aria-label="上移" type="button" class="btn-icon" :disabled="!i" @click="moveUp(i)"><ArrowUp :size="15"/></button>
                <button aria-label="移除" class="btn-icon" type="button" @click="group.splice(i,1)"><Trash2 :size="15"/></button>
              </div></td>
            </tr></tbody>
          </table>
        </div>
        <h3>添加一项作业</h3>
      </div>
      <div class="form-grid">
        <label class="field">任务类型<select aria-label="任务类型" v-model="kind">
          <option v-for="t in types" :key="t.kind" :value="t.kind">{{ t.title }}</option>
        </select></label>
        <label class="field">任务名称<input v-model.trim="title" required></label>
        <label class="field">派工通道<select v-model="lane" aria-label="派工通道">
          <option v-for="l in lanes" :key="l.id" :value="l.id">{{ l.title }}</option>
        </select></label>
        <label class="field">优先级（9 最高）<input type="number" v-model.number="priority" min="1" max="9" required></label>
        <template v-if="!scheduled">
          <label class="field">最早开工时刻<input type="datetime-local" v-model="due"></label>
          <label class="field">回执发往<input v-model.trim="callback" placeholder="岗位、柜组或收件人"></label>
        </template>
        <template v-if="byPeriod">
          <label class="field">报表起日<input type="date" v-model="begin"></label>
          <label class="field">报表止日<input type="date" v-model="end" :min="begin"></label>
        </template>
        <label v-if="byDay" class="field">业务日期<input v-model="day" type="date"></label>
        <label v-if="bySku" class="field">商品货号<input v-model.trim="sku" placeholder="全部商品"></label>
        <label v-if="kind==='ledger_extract'" class="field">科目号<input v-model.trim="account" placeholder="全部科目"></label>
        <label v-if="kind==='counter_post'" class="field">清算渠道<select aria-label="清算渠道" v-model="channel">
          <option v-for="(v,k) in methods" :key="k" :value="k">{{ v }}</option>
        </select></label>
        <label v-if="kind==='stock_check'" class="field-inline"><input type="checkbox" v-model="alertsOnly">只列预警商品</label>
        <label v-if="hasLimit" class="field">最多处理（{{ card.unit }}）<input type="number" v-model.number="taskLimit" min="1" required></label>
        <label v-if="kind==='sync'" class="field">同步方向<select v-model="syncDirection">
          <option value="both">双向交换</option><option value="up">仅回传</option><option value="down">仅接收</option>
        </select></label>
        <template v-if="kind==='price_change'">
          <label class="field">批复说明<input v-model.trim="details" placeholder="默认使用任务名称"></label>
          <label class="field">商品货号<input v-model.trim="sku"></label>
          <label class="field">新价格（{{ jobStore.currency }}）<input v-model="total" type="number" :step="amountStep(jobStore.currency)"></label>
          <button type="button" class="btn" @click="addPrice" :disabled="!sku||Number(total)<=0">加入调价清单</button>
          <div class="span-all row-between" v-for="(p,i) in priced" :key="i">
            <span>{{ p.name }}　{{ p.sku }}</span><strong>{{ money(p.price,jobStore.currency,true) }}</strong>
            <button type="button" class="btn-link" @click="priced.splice(i,1)">移除</button>
          </div>
        </template>
        <p v-if="byDay||byPeriod" class="subtle span-all">业务日期留空按任务执行日处理。</p>
        <p v-if="hints[kind]" class="subtle span-all">{{ hints[kind] }}</p>
        <template v-if="card.document">
          <label v-if="!scheduled" class="field span-all">输出名称<input v-model.trim="outputName" :placeholder="card.document"></label>
          <div class="span-all row-wide wrap">
            <label class="field-inline"><input type="checkbox" v-model="sign">主管复核</label>
            <label class="field-inline"><input type="checkbox" v-model="publish">发布到报表柜</label>
          </div>
        </template>
        <template v-if="!scheduled">
          <label v-if="!batching" class="field">前置任务<input v-model.trim="parent" placeholder="前置任务编号"></label>
          <label class="field">交接备注<input v-model.trim="tip"></label>
        </template>
      </div>
      <template v-if="scheduled">
        <PlanFields v-model="plan"/>
        <div class="row-between">
          <strong>首批执行时刻</strong>
          <button type="button" class="btn" @click="preview" :disabled="working||!plan.begin_date||!plan.first_at||plan.repeat_value<1">预览计划</button>
        </div>
        <div class="stack-tight" v-if="slots.length">
          <div class="row-between" v-for="s in slots" :key="s.local">
            <span>{{ stamp(s.branch) }}　周{{ week[Number(s.day)-1] }}</span>
            <span class="subtle" v-if="s.local!==s.branch">计划时区 {{ stamp(s.local) }}</span>
            <span class="tag" :class="{green:s.working}">{{ s.working?'营业日':'休息日' }}</span>
          </div>
        </div>
      </template>
      <button v-if="batching" type="button" class="btn" :disabled="!title||needPrices" @click="stage"><Plus :size="16"/>加入批次</button>
    </div>
  </Modal>
</template>
