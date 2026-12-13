<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { current, issue } from '@/core/district'
import { chargeNames } from '@/core/mall'
import { progress, type Accounts, type Entry, type Estimate } from '@/core/bursar'
import { currency } from '@/core/station'
import { money } from '@/core/format'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { separate } from '@/core/register'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import Tellers from './Tellers.vue'

const props=defineProps<{order:string;tenant:string;asOf:string;merchants:Record<string,string>}>()
const emit=defineEmits<{close:[];created:[id:string]}>()
const options=reactive({
  tenant:props.tenant,as_of:props.asOf,due_by:'',remitting:props.asOf,partial:true,
  orders:props.order,funds:[] as string[],kinds:[] as string[],
})
const title=ref('')
const date=current(()=>({as_of:options.as_of}))
const accounts=useRead<Accounts>('mall/funds',date)
const preview=ref<Estimate>()
const forms=computed(()=>({
  tenant:options.tenant||undefined,as_of:options.as_of,due_by:options.due_by||undefined,
  remitting:options.remitting,partial:options.partial,orders:separate(options.orders),funds:options.funds,kinds:options.kinds,
}))
const {perform,working,reason}=useAction()
watch(options,()=>preview.value=undefined)
function save(){
  perform(async()=>{
    if(!preview.value?.totals.count){
      preview.value=await issue<Estimate>('mall/instructions/preview',forms.value)
      return
    }
    const record=await issue<Entry>('mall/instructions',{...forms.value,title:title.value})
    notify('付款草案已编制',record.id)
    emit('created',record.id)
  },true)
}
</script>

<template>
  <Modal title="编制付款" size="xl" subtitle="会计室　·　按到期和专户余额分配付款"
    :submit="preview?.totals.count?'生成草案':'付款试算'" :pending="working" :error="reason"
    @submit="save" @close="emit('close')">
    <div class="stack">
      <div v-if="!preview?.totals.count" class="form-grid three">
        <label class="field"><span>商户</span>
          <select v-model="options.tenant">
            <option value="">全店商户</option>
            <option v-for="(label,k) in merchants" :key="k" :value="k">{{k}} · {{label}}</option>
          </select>
        </label>
        <label class="field span-2"><span>指定应付单号</span>
          <input v-model.trim="options.orders" placeholder="多张用逗号或空格分开，留空选全部">
        </label>
        <label class="field"><span>核算日期</span><input type="date" v-model="options.as_of" required></label>
        <label class="field"><span>最迟到期日</span><input type="date" v-model="options.due_by"></label>
        <label class="field"><span>拟汇款日</span><input type="date" v-model="options.remitting" required></label>
        <div class="field span-2">
          <span>范围 · 不勾选时考虑全部款项</span>
          <div class="row-tight wrap">
            <label v-for="(label,k) in chargeNames" :key="k" class="field-inline">
              <input type="checkbox" :value="k" v-model="options.kinds">{{label}}
            </label>
          </div>
        </div>
        <label class="field-inline"><input type="checkbox" v-model="options.partial">允许拆付</label>
        <div class="field span-all">
          <span>付款专户 · 不勾选时使用全部在用专户</span>
          <AsyncState :loading="accounts.loading.value" :error="accounts.error.value" :empty="!accounts.data.value?.items.length"
            label="请先在资金专户登记开户行和初始余额" @retry="accounts.refresh">
            <div class="row-tight wrap">
              <label v-for="r in accounts.data.value?.items" :key="r.id" class="field-inline">
                <input type="checkbox" :value="r.id" v-model="options.funds">
                {{r.name}} · {{r.bank}} · 可支 {{money(r.available,currency,true)}}
              </label>
            </div>
          </AsyncState>
        </div>
      </div>
      <template v-if="preview">
        <dl class="paper-band">
          <div><dt>到期可付 · {{currency}}</dt><dd>{{money(preview.to_remit,currency,true)}}</dd></div>
          <div><dt>安排 {{preview.totals.count||0}} 笔</dt><dd>{{money(preview.totals.amount||0,currency)}}</dd></div>
          <div><dt>预计费用</dt><dd>{{money(preview.totals.fees||0,currency)}}</dd></div>
          <div><dt>专户合计支出</dt><dd>{{money(preview.totals.total||0,currency,true)}}</dd></div>
        </dl>
        <template v-if="preview.totals.count">
          <div class="row-between wrap">
            <h3>{{preview.as_of}}　{{preview.parties}} 户 · {{preview.bank.batches.length}} 批</h3>
            <button type="button" class="btn-link" @click="preview=undefined">返回修改条件</button>
          </div>
          <div class="surface grid-wrap">
            <table class="grid-table small">
              <thead><tr><th>收款商户</th><th>应付单</th><th>收款指示</th><th>付款行</th>
                <th class="num">汇款额</th><th class="num">手续费</th><th>预计到账</th></tr></thead>
              <tbody><tr v-for="r in preview.bank.instructions" :key="r.ref">
                <td>{{r.title}}<p class="subtle">{{r.seller}}</p></td><td class="mono">{{r.order}}</td>
                <td class="mono">{{r.recipient}}</td><td>{{r.bank}}</td>
                <td class="num">{{money(r.amount,currency)}}</td><td class="num">{{money(r.fee,currency)}}</td><td>{{r.arrival}}</td>
              </tr></tbody>
            </table>
          </div>
          <Tellers :rows="preview.plan.tellers"/>
          <label class="field"><span>交接标题</span>
            <input v-model.trim="title" :placeholder="'商户付款 '+options.as_of">
          </label>
        </template>
        <p v-else class="hint-block">未排出付款，请检查到期日、收款指示和专户可支用余额。</p>
        <p class="subtle">受限 {{preview.restricted.length}} 项　暂不能付 {{preview.unavailable.length}} 项　未安排 {{preview.plan.pending.length}} 项</p>
        <details v-if="preview.restricted.length">
          <summary>受限明细</summary>
          <div class="surface grid-wrap"><table class="grid-table small">
            <thead><tr><th>原单</th><th>商户</th><th class="num">未付</th><th class="num">受限</th>
              <th class="num">在途</th><th>状态</th></tr></thead>
            <tbody><tr v-for="r in preview.restricted" :key="r.id">
              <td class="mono">{{r.id}}</td><td>{{r.tenant}}</td><td class="num">{{money(r.outstanding,currency)}}</td>
              <td class="num">{{money(r.blocked,currency)}}</td><td class="num">{{money(r.in_progress,currency)}}</td>
              <td><StateTag :value="r.state" :terms="progress"/></td>
            </tr></tbody>
          </table></div>
        </details>
      </template>
    </div>
  </Modal>
</template>
