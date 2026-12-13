<script setup lang="ts">
import { computed, ref } from 'vue'
import { Download } from 'lucide-vue-next'
import { actions, progress, type BankFile, type Instruction, type Repricing } from '@/core/bursar'
import { current, deliver, issue } from '@/core/district'
import { money, signedMoney, stamp } from '@/core/format'
import { currency, today } from '@/core/station'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import StateTag from '@/shared/StateTag.vue'
import Tellers from './Tellers.vue'
import AdviceLedger from './AdviceLedger.vue'
import BankReturn from './BankReturn.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[];book:[id:string]}>()
const path='mall/instructions/'+props.id
const {data:r,error,loading,refresh}=useRead<Instruction>(path,current())
const {perform,working,reason}=useAction()
const tab=ref('list')
const action=ref('')
const transfer=ref(false)
const files=ref<BankFile[]>([])
const receiving=ref(false)
const day=ref(today.value)
const roll=ref(0)
const inTransit=computed(()=>['sent','partial','closed'].includes(r.value?.state||''))
const repriced=useRead<Repricing>(path+'/compare',current(()=>({as_of:day.value})),()=>tab.value==='compare')
async function changed(){
  await refresh()
  roll.value++
  emit('changed')
}
function sign(memo:string){
  perform(async()=>{
    const method=action.value==='withdraw'?'withdraw':'review'
    await issue(path+'/'+method,{action:action.value,memo})
    notify(actions[action.value]+'完成',props.id)
    action.value=''
    tab.value='list'
    await changed()
  },true)
}
function send(){
  perform(async()=>{
    const receipt=await issue<{files:BankFile[]}>(path+'/send')
    files.value=receipt.files
    transfer.value=false
    tab.value='file'
    await changed()
    notify('已登记银行交接',receipt.files.length+' 个付款文件可领取')
  },true)
}
function save(file:BankFile){
  deliver({...file,mime:'application/octet-stream'})
}
async function processed(){
  receiving.value=false
  await changed()
  tab.value='audit'
}
</script>

<template>
  <Modal size="xl" drawer :title="r?.title||'付款申请'" :subtitle="id"
    :error="action||transfer?'':reason" :pending="working" @close="emit('close')">
    <AsyncState :loading="loading&&!r" :error="error" @retry="refresh">
      <div v-if="r" class="stack">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :terms="progress" :value="r.state"/>{{r.settlement}}　{{r.parties}} 户 · {{r.orders}} 笔
          </div>
          <span class="subtle">{{r.creator}} 制单　{{stamp(r.created)}}</span>
        </div>
        <dl class="paper-band dark">
          <div><dt>付款总额 · {{currency}}</dt><dd>{{money(r.total,currency,true)}}</dd></div>
          <div><dt>预计费用</dt><dd>{{money(r.charges,currency)}}</dd></div>
          <div><dt>净到账</dt><dd>{{money(r.settled,currency)}}</dd></div>
          <div><dt>未到账</dt><dd>{{money(r.total-r.settled,currency)}}</dd></div>
        </dl>
        <div v-if="r.reviewer||r.report" class="hint-block">
          <strong>{{r.reviewer}}　{{stamp(r.issued)}}</strong> {{r.report}}
          <p v-if="r.delivered">柜面交接　{{stamp(r.delivered)}}</p>
        </div>
        <nav class="tabs">
          <button :aria-pressed="tab==='list'" @click="tab='list'">付款行</button>
          <button v-if="r.state==='draft'" :aria-pressed="tab==='compare'" @click="tab='compare'">复算差异</button>
          <button :aria-pressed="tab==='file'" @click="tab='file'">银行分批 · {{r.batches.length}}</button>
          <button v-if="inTransit" :aria-pressed="tab==='audit'" @click="tab='audit'">回单核对</button>
        </nav>
        <template v-if="tab==='list'">
          <div class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>序号 / 商户</th><th>应付单</th><th>收款指示</th><th>预计到账</th><th class="num">金额</th>
                <th class="num">费用</th><th class="num">已付</th><th>状态</th></tr></thead>
              <tbody><tr v-for="a in r.rows" :key="a.id">
                <td>{{a.seq}} / {{a.tenant}}</td>
                <td><button class="stub-number" @click="emit('book',a.obligation)">{{a.obligation}}</button></td>
                <td class="mono">{{a.destination}}</td><td>{{a.expected}}</td>
                <td class="num">{{money(a.amount,currency)}}</td><td class="num">{{money(a.fee,currency)}}</td>
                <td class="num">{{money(a.settled,currency)}}</td><td><StateTag :value="a.state" :terms="progress"/></td>
              </tr></tbody>
            </table>
          </div>
          <h3>制单时专户分配</h3>
          <Tellers :rows="r.tellers"/>
        </template>
        <template v-if="tab==='compare'">
          <label class="field-inline">复算日 <input type="date" v-model="day"></label>
          <AsyncState :error="repriced.error.value" :loading="repriced.loading.value" @retry="repriced.refresh">
            <template v-if="repriced.data.value">
              <dl class="paper-band">
                <div><dt>原支出</dt><dd>{{money(repriced.data.value.original.total,currency)}}</dd></div>
                <div><dt>现支出</dt><dd>{{money(repriced.data.value.review.total||0,currency)}}</dd></div>
                <div><dt>现笔数</dt><dd>{{repriced.data.value.review.count||0}}</dd></div>
                <div><dt>差异</dt><dd>{{repriced.data.value.differences.length}} 行</dd></div>
              </dl>
              <div v-if="repriced.data.value.differences.length" class="surface grid-wrap">
                <table class="grid-table small">
                  <thead><tr><th>应付单 / 专户</th><th>收款指示</th><th class="num">原金额</th><th class="num">复算</th>
                    <th class="num">金额变动</th><th class="num">费用变动</th></tr></thead>
                  <tbody><tr v-for="(a,i) in repriced.data.value.differences" :key="i">
                    <td>{{a.order}}<p class="subtle">{{a.fund}}</p></td><td>{{a.recipient}}</td>
                    <td class="num">{{money(a.first.amount||0,currency)}}</td><td class="num">{{money(a.now.amount||0,currency)}}</td>
                    <td class="num">{{signedMoney(a.change,currency)}}</td><td class="num">{{signedMoney(a.fees,currency)}}</td>
                  </tr></tbody>
                </table>
              </div>
              <p v-else class="hint-block">现有余额及收款去向与制单时一致。</p>
            </template>
          </AsyncState>
        </template>
        <template v-if="tab==='file'">
          <div class="surface grid-wrap"><table class="grid-table small">
            <thead><tr><th>银行 / 批号</th><th>专户</th><th>编码</th><th>到账日</th>
              <th class="num">笔数</th><th class="num">金额</th><th class="num">费用</th></tr></thead>
            <tbody><tr v-for="b in r.batches" :key="b.batch">
              <td>{{b.bank}}<p class="subtle">{{b.batch}}</p></td><td class="mono">{{b.account}}</td>
              <td>{{b.encoding}}<p class="subtle">{{b.bytes}} 字节</p></td><td>{{b.arrival}}</td><td class="num">{{b.count}}</td>
              <td class="num">{{money(b.amount,currency)}}</td><td class="num">{{money(b.fee,currency)}}</td>
            </tr></tbody>
          </table></div>
          <div v-for="f in files" :key="f.batch" class="row-between wrap">
            <span>{{f.name}}　{{f.bytes}} 字节</span>
            <button class="btn" @click="save(f)"><Download :size="16"/>取付款文件</button>
          </div>
          <p v-if="!files.length" class="hint-block">核准后交接，按银行分批领取付款文件。</p>
        </template>
        <AdviceLedger v-if="tab==='audit'" :path="path" :key="roll" @changed="changed" @book="emit('book',$event)"/>
      </div>
    </AsyncState>
    <template v-if="r" #actions>
      <template v-if="r.state==='draft'">
        <button class="btn" @click="action='return'">退回制单</button>
        <button class="btn-primary" @click="action='approve'">授权付款</button>
      </template>
      <button v-if="r.state==='authorized'" class="btn" @click="action='withdraw'">撤回授权</button>
      <button v-if="r.state==='authorized'" class="btn-primary" @click="transfer=true">银行交接</button>
      <button v-if="['sent','partial'].includes(r.state)" class="btn" @click="send">重取付款文件</button>
      <button v-if="inTransit" class="btn-primary" @click="receiving=true">登记回单</button>
    </template>
  </Modal>
  <OfficeNote v-if="action&&r" :title="actions[action]" :subtitle="r.id" :error="reason" :pending="working"
    @close="action=''" @save="sign">
    <p>{{r.parties}} 户，{{r.orders}} 笔，共 {{money(r.total,currency,true)}}，另计费用 {{money(r.charges,currency,true)}}。</p>
  </OfficeNote>
  <Modal v-if="transfer&&r" title="银行交接" :subtitle="id" size="sm" submit="登记交接" :error="reason" :pending="working"
    @submit="send" @close="transfer=false">
    <p>请确认交付 {{r.batches.length}} 批，共 {{money(r.total,currency,true)}}。交接后按银行回单核销。</p>
  </Modal>
  <BankReturn v-if="receiving&&r" :record="r" @close="receiving=false" @saved="processed"/>
</template>
