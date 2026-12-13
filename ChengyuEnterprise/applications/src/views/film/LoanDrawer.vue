<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CheckCheck, FilePlus2, Printer, Scan, RotateCcw } from 'lucide-vue-next'
import { current, issue, shortName } from '@/core/district'
import { today, shopId, workstation } from '@/core/station'
import { usage, leaves, directions, serial, type Loan, type Card } from '@/core/film'
import { money, stamp, shiftDays } from '@/core/format'
import { useJump } from '@/core/params'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import Strip from './Strip.vue'

interface Image {
  card:Card
  text:string[]
  caption:string
  reader:string
  position:number
}
interface Impression {
  id:string
  copies:number
  paper:number
  status:string
  operator:string
  last_error:string
  created_at:string
}
interface Output {
  printed:number
  copies:number
  items:{serial:number;reference:string;available:number;paper:number;gap:number;jobs:Impression[]}[]
}
const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];refresh:[];folder:[id:string]}>()
const jump=useJump()
const path='film-readers/'+props.id
const tab=ref('slips')
const decision=ref('')
const positions=ref<number[]>([])
const proof=ref<Image>()
const {data:item,error,loading,refresh}=useRead<Loan>(path,current())
const copies=useRead<Output>(path+'/copies',current(),()=>tab.value==='prints')
const {reason,working,perform}=useAction()
const source=computed(()=>shopId.value===item.value?.branch)
const visitor=computed(()=>shopId.value===item.value?.store_id)
const available=computed(()=>visitor.value&&item.value?.status==='issued'&&!item.value.overdue)
const loan=ref(shiftDays(today.value,3))
const allowed=ref(1)
const qty=ref(1)
const target=ref('')
const title=ref('')
const terms:Record<string,string>={
  issue:'签发调阅联',decline:'退回申请',extend:'续借',withdraw:'撤回申请',return:'确认交还',print:'送打印',attach:'补入差异单',
}
const statuses:Record<string,string>={printed:'已打印',sent:'待回执',queued:'排队中',cancelled:'已取消'}
watch(item,r=>{
  if(!r)return
  loan.value=shiftDays(r.expires||today.value,3)
  allowed.value=r.copies
  target.value=r.related||''
  positions.value=r.items.map(x=>x.position)
})
function choose(name:string) {
  decision.value=name
  reason.value=''
}
async function update() {
  await Promise.all([refresh(),copies.refresh()])
  emit('refresh')
}
function display(position:number) {
  perform(async()=>{
    proof.value=await issue<Image>(path+'/view',{position})
    if(item.value)item.value={...item.value,view_count:item.value.view_count+1}
    emit('refresh')
  },true)
}
function submit(memo='') {
  perform(async()=>{
    const operation=decision.value
    let note=props.id
    if(operation==='print'){
      const batch=await issue<{jobs:Impression[]}>(path+'/print',{copies:qty.value,positions:positions.value})
      const printed=batch.jobs.filter(r=>r.status==='printed').length
      note='提交 '+batch.jobs.length+' 项，完成 '+printed+' 项'
      tab.value='prints'
    }else if(operation==='attach'){
      const result=await issue<{attachment:number;case:string}>(path+'/attach',{
        positions:positions.value,case:target.value,title:title.value,
      })
      note=result.case+' · 附件 '+result.attachment
    }else {
      await issue<Loan>(path+'/'+operation,{
        reply:memo,memo,reason:memo,expires:loan.value,copies:allowed.value,
      })
    }
    notify(terms[operation]+'已办理',note)
    decision.value=''
    await update()
  },true)
}
</script>

<template>
  <Modal :title="item?.label||'调阅登记'" :subtitle="id" size="xl" drawer :error="decision?'':reason"
    :pending="working" @close="emit('close')">
    <AsyncState :loading="loading&&!item" :error="error" @retry="refresh">
      <div class="stack" v-if="item">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="item.status" :terms="usage"/>
            <strong>{{shortName(item.store_id)}} · {{item.reader}}</strong>
            <span class="gloss">{{stamp(item.opened)}} 申请</span>
          </div>
          <span class="gloss">原件由 {{shortName(item.branch)}} 保管</span>
        </div>
        <p class="attention-line" v-if="item.pending_since">{{item.note}}，回执待传。</p>
        <p class="attention-line" v-if="item.overdue">借期已过，请联系保管店续借或交还。</p>
        <dl class="paper-band dark">
          <div><dt>原件</dt><dd>{{item.summary.documents}}<span>份</span></dd></div>
          <div><dt>占用底片</dt><dd>{{item.summary.pages}}<span>页</span></dd></div>
          <div><dt>查看</dt><dd>{{item.view_count}}<span>次</span></dd></div>
          <div><dt>打印</dt><dd>{{item.print_count}}<span>联</span></dd></div>
        </dl>
        <div class="split-fields">
          <dl class="slip-rows">
            <dt>用途</dt><dd>{{item.reason}}</dd>
            <dt>卷号</dt><dd class="mono">{{item.volume}}</dd>
            <dt>关联业务</dt><dd>{{item.related||'—'}}</dd>
            <dt>申请店</dt><dd>{{item.store_id}} · {{item.reader}}</dd>
          </dl>
          <dl class="slip-rows">
            <dt>复核员</dt><dd>{{item.reviewer||'—'}}　{{stamp(item.issued)}}</dd>
            <dt>限阅至</dt><dd>{{item.expires||'—'}}</dd>
            <dt>每件联数</dt><dd>{{item.copies}} 联</dd>
            <dt>意见</dt><dd>{{item.reply||'—'}}</dd>
          </dl>
        </div>
        <nav class="tabs">
          <button :aria-pressed="tab==='slips'" @click="tab='slips'">调阅清单</button>
          <button :aria-pressed="tab==='prints'" @click="tab='prints'">出纸记录</button>
          <button :aria-pressed="tab==='log'" @click="tab='log'">经办记录</button>
          <button v-if="item.mirror" :aria-pressed="tab==='mirror'" @click="tab='mirror'">总目回执</button>
        </nav>
        <div v-if="tab==='slips'" class="surface">
          <div class="paper-control" v-if="available">
            <span>选中 {{positions.length}} / {{item.items.length}} 件</span>
            <div class="actions">
              <button v-if="workstation.role==='hq'" class="btn" :disabled="!positions.length" @click="choose('attach')"><FilePlus2 :size="16"/>补入差异单</button>
              <button class="btn-primary" :disabled="!positions.length||!item.copies" @click="choose('print')"><Printer :size="16"/>打印所选</button>
            </div>
          </div>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead>
                <tr><th v-if="available">选件</th><th>单据</th><th>营业日</th><th>编号</th><th>底片</th><th class="num">金额</th><th>已提交</th><th v-if="available">调阅</th></tr>
              </thead>
              <tbody>
                <tr v-for="r of item.items" :key="r.position">
                  <td v-if="available"><input type="checkbox" v-model="positions" :value="r.position" :aria-label="'选取 '+r.reference"></td>
                  <td><strong class="mono">{{r.reference}}</strong><span class="aux">{{r.label}}</span></td>
                  <td>{{r.day}}</td><td>{{serial(r.serial)}}</td><td>{{leaves(r.leaf,r.span)}}</td>
                  <td class="num">{{money(r.amount,item.currency,true)}}</td><td>{{r.ordered}} 联</td>
                  <td v-if="available"><button class="btn-link" @click="display(r.position)"><Scan :size="15"/>查原件</button></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <AsyncState v-if="tab==='prints'" :loading="copies.loading.value" :error="copies.error.value" @retry="copies.refresh">
          <div class="surface" v-for="output of copies.data.value?.items" :key="output.serial">
            <div class="section-heading">
              <strong class="mono">{{output.reference}}</strong><span>实出 {{output.paper}} 联　剩余 {{output.available}} 联</span>
            </div>
            <div v-for="job of output.jobs" :key="job.id" class="body-line">
              <span class="mono">{{job.id}}</span>
              <span>{{job.operator}}　{{stamp(job.created_at)}}</span>
              <span>{{statuses[job.status]||job.status}}　{{job.last_error}}　{{job.paper}} / {{job.copies}}</span>
            </div>
          </div>
        </AsyncState>
        <div class="surface" v-if="tab==='log'">
          <div v-for="r of item.actions" :key="r.line" class="body-line">
            <div><strong>{{directions[r.event]||r.event}}</strong><span class="aux">{{stamp(r.occurred)}}</span></div>
            <span>{{shortName(r.store_id)}} · {{r.operator}}</span><span>{{r.job}} {{r.memo}}</span>
          </div>
        </div>
        <dl class="slip-rows" v-if="tab==='mirror'&&item.mirror">
          <dt>登记号</dt>
          <dd><button class="stub-number" @click="emit('folder',item.mirror.folder)">{{item.mirror.folder}}</button></dd>
          <dt>中心进度</dt><dd><StateTag :value="item.mirror.status" :terms="usage"/></dd>
          <dt>登记时间</dt><dd>{{stamp(item.mirror.issued)}}</dd>
          <dt>凭单与底片</dt><dd>{{item.mirror.originals}} 份 · {{item.mirror.pages}} 页</dd>
          <dt>印制联</dt><dd>{{item.mirror.impressions}} 联</dd>
          <dt>最近确认</dt><dd>{{stamp(item.acknowledged)}}</dd>
        </dl>
        <Modal v-if="proof" :title="proof.card.reference" :subtitle="item.volume+' · '+serial(proof.card.number)" size="lg" @close="proof=undefined">
          <Strip :lines="proof.text" :caption="proof.caption" :subtitle="proof.reader"/>
        </Modal>
        <Modal v-if="decision==='print'" title="打印调阅联" :subtitle="'已选 '+positions.length+' 份原件'" size="sm"
          submit="送打印" :pending="working" :error="reason" @close="choose('')" @submit="submit()">
          <label class="field"><span>每件印制联数</span><input type="number" v-model.number="qty" min="1" :max="item.copies" required></label>
        </Modal>
        <Modal v-else-if="decision==='attach'" title="追加原始资料" :subtitle="'选取 '+positions.length+' 份原件'"
          submit="保存为附件" :pending="working" :error="reason" @close="choose('')" @submit="submit()">
          <div class="stack">
            <label class="field"><span>差异单号</span><input required v-model.trim="target"></label>
            <label class="field"><span>附件题名</span><input v-model.trim="title" placeholder="柜面留存联"></label>
          </div>
        </Modal>
        <OfficeNote v-else-if="decision" :title="terms[decision]" :subtitle="id" :confirm="terms[decision]"
          :pending="working" :error="reason" @close="choose('')" @save="submit">
          <label v-if="decision==='issue'||decision==='extend'" class="field">
            <span>限阅至</span><input v-model="loan" type="date" required>
          </label>
          <label v-if="decision==='issue'" class="field">
            <span>每件允许印制</span><input v-model.number="allowed" type="number" min="0" required>
          </label>
        </OfficeNote>
      </div>
    </AsyncState>
    <template #actions v-if="item">
      <button v-if="source&&workstation.role==='hq'" class="btn-link" @click="jump.move('/hq/films',{id:item.volume})">打开原卷</button>
      <span class="grow"/>
      <template v-if="item.status==='requested'">
        <button v-if="visitor" class="btn" @click="choose('withdraw')">撤回申请</button>
        <button v-if="source" class="btn" @click="choose('decline')">退回申请</button>
        <button v-if="source" class="btn-primary" @click="choose('issue')"><CheckCheck :size="16"/>签发调阅联</button>
      </template>
      <template v-else-if="item.status==='issued'">
        <button v-if="source" class="btn" @click="choose('extend')">续借</button>
        <button v-if="visitor" class="btn-primary" @click="choose('return')"><RotateCcw :size="16"/>确认交还</button>
      </template>
      <button class="btn" v-else @click="emit('close')">关闭</button>
    </template>
  </Modal>
</template>
