<script setup lang="ts">
import { computed, ref } from 'vue'
import { Archive, PencilLine } from 'lucide-vue-next'
import { shopId, online } from '@/core/station'
import { current, issue, bookName, shortName } from '@/core/district'
import { mandateStates, routeNames, instructions, decision, editChair, seatPayload,
  type MandateState, type Notice, type Chair, type DraftChair } from '@/core/agency'
import { money, numeric, stamp } from '@/core/format'
import { notify, useAction } from '@/core/notices'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import LogSteps from '@/shared/LogSteps.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import ChairFields from './ChairFields.vue'

const props=defineProps<{code:string;local:boolean}>()
const emit=defineEmits<{changed:[];close:[]}>()
const jump=useJump()
const base=computed(()=>'agency/mandates/'+props.code)
const {perform,working,reason}=useAction()
const {data:paper,loading,error,refresh}=useRead<Notice>(base,current(()=>({local:props.local?1:undefined})))
const ours=computed(()=>paper.value?.home===shopId.value)
const editable=computed(()=>paper.value&&online.value&&!props.local&&instructions[paper.value.state].length>0)
const events=computed(()=>[...(paper.value?.history||[])].reverse().map(e=>({
  what:e.business?bookName(e.business)+' · '+(routeNames[e.after_state||'']?.[0]||'调整经办')
    :mandateStates[e.after_state||'']?.[0]||e.action,
  when:e.acted, who:e.operator,note:e.notes,
})))
const seat=ref<DraftChair>()
const action=ref<MandateState>()
function change(chair:Chair) {
  reason.value=''
  seat.value=editChair(chair,paper.value!.currency)
}
function submit(memo:string) {
  perform(async()=>{
    if (action.value) {
      await issue(base.value+'/review',{state:action.value,memo})
      notify('主办通知已处理',mandateStates[action.value][0])
    } else if (seat.value&&paper.value) {
      await issue(base.value+'/seats/'+seat.value.book,{...seatPayload(seat.value,paper.value.currency),memo})
      notify('席位设置已调整',bookName(seat.value.book))
    } else {
      await issue(base.value+'/receive')
      notify('已更新门店留存联',props.code)
    }
    seat.value=action.value=undefined
    emit('changed')
    await refresh()
  },!!seat.value||!!action.value)
}
function label(code:MandateState) {
  return code==='signed'&&paper.value?.state==='suspended'?'恢复办理':decision[code]
}
</script>

<template>
  <Modal :title="paper?.label||'主办通知'" :subtitle="code" size="xl" drawer @close="emit('close')">
    <AsyncState :loading="loading&&!paper" :error="error" @retry="refresh">
      <div v-if="paper" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :terms="mandateStates" :value="paper.state"/>
            <strong>{{shortName(paper.home)}} · {{paper.currency}}</strong>
          </div>
          <small class="gloss">{{paper.issuer}} 制单　{{stamp(paper.started)}}</small>
        </div>
        <p v-if="paper.checked_at" class="attention-line">留存联最近收于 {{stamp(paper.checked_at)}}</p>
        <div class="split-fields">
          <dl class="slip-rows">
            <dt>生效期间</dt><dd>{{paper.effective}} 至 {{paper.valid_until||'另行通知'}}</dd>
            <dt>值班电话</dt><dd>{{paper.contact||'—'}}</dd>
            <dt>交接登记</dt>
            <dd>
              <button class="stub-number" v-if="ours" @click="jump.move('/hq/handoff',{run:paper.run_id})">{{paper.run_id}}</button>
              <span v-else>{{paper.run_id}}</span>
            </dd>
            <dt>会核底稿</dt>
            <dd>
              <button v-if="paper.comparison&&ours" class="stub-number" @click="jump.move('/hq/balance',{id:paper.comparison})">{{paper.comparison}}</button>
              <span v-else>{{paper.comparison||'—'}}</span>
            </dd>
          </dl>
          <dl class="slip-rows">
            <dt>办理说明</dt><dd>{{paper.rule_note||'—'}}</dd>
            <dt>最后签批人</dt><dd>{{paper.reviewed_by||'—'}}</dd>
            <dt>签批日期</dt><dd>{{stamp(paper.confirmed)}}</dd>
            <dt>签批意见</dt><dd>{{paper.review_note||'—'}}</dd>
          </dl>
        </div>
        <section class="surface">
          <header class="desk-title"><h3>主办席位</h3><span class="gloss">合计 {{paper.items.length}} 个</span></header>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr>
                <th>分册</th><th>承办席</th><th>设置</th><th>异店</th><th class="num">自办额</th>
                <th>回执期限</th><th v-if="editable" class="stick">操作</th>
              </tr></thead>
              <tbody>
                <tr v-for="c of paper.items" :key="c.book">
                  <td class="nowrap">{{bookName(c.book)}}<span class="aux">{{c.scope_id}}</span></td>
                  <td>{{c.office}}<span class="aux">{{c.clerk}}</span></td>
                  <td><StateTag :terms="routeNames" :value="c.mode"/></td>
                  <td class="nowrap">{{c.accepts_remote?'接受':'不接受'}}</td>
                  <td class="num">{{c.book==='sales'?money(c.allowance,paper.currency,true):'—'}}</td>
                  <td>{{c.book==='sales'?c.validity+' 天':'—'}}</td>
                  <td v-if="editable" class="stick">
                    <button class="btn-link" @click="change(c)"><PencilLine :size="14"/>调整</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
        <dl class="paper-band surface" v-if="paper.sales?.applications">
          <div><dt>退货申请</dt><dd>{{numeric(paper.sales.applications)}}</dd></div>
          <div><dt>已退款</dt><dd>{{numeric(paper.sales.settled)}}</dd></div>
          <div><dt>实付金额</dt><dd>{{money(paper.sales.cash,paper.currency,true)}}</dd></div>
        </dl>
        <LogSteps heading="办理记录" :events="events"/>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="ours&&online" :disabled="working" class="btn" @click="submit('')"><Archive :size="14"/>领留存联</button>
      <template v-if="paper&&editable">
        <button v-for="k of instructions[paper.state]" :key="k" :class="k==='signed'?'btn-primary':'btn'"
          @click="reason='';action=k">{{label(k)}}</button>
      </template>
    </template>
  </Modal>
  <OfficeNote v-if="action" :title="label(action)" :subtitle="paper?.label" :pending="working" :error="reason"
     :confirm="label(action)" @close="action=undefined" @save="submit"/>
  <OfficeNote v-if="seat&&paper" :title="'调整'+bookName(seat.book)" :subtitle="code" :pending="working"
      :error="reason" @close="seat=undefined" @save="submit" prompt="调整说明">
    <ChairFields :unit="paper.currency" v-model="seat"/>
  </OfficeNote>
</template>
