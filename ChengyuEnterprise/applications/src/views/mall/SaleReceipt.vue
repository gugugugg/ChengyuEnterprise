<script setup lang="ts">
import { ref } from 'vue'
import { read } from '@/core/district'
import { type Split, dailyState } from '@/core/mall'
import { currency, shop } from '@/core/station'
import { money, percent } from '@/core/format'
import { useJump } from '@/core/params'
import { useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{initial:string}>()
defineEmits<{close:[];show:[key:string]}>()
const jump=useJump()
const key=ref(props.initial)
const r=ref<Split>()
const {working,perform,reason}=useAction()
function search(){
  perform(async()=>{r.value=await read<Split>('mall/receipts/'+encodeURIComponent(key.value))},true)
}
if(key.value)search()
</script>

<template>
  <Modal title="按小票查分摊" :subtitle="shop.name" size="lg" submit="查询" :pending="working" :error="reason"
    @close="$emit('close')" @submit="search">
    <div class="stack">
      <label class="field"><span>销售小票号</span><input v-model.trim="key" required @input="r=undefined"></label>
      <template v-if="r">
        <dl class="paper-band">
          <div><dt>销售金额</dt><dd>{{money(r.amount,currency,true)}}</dd></div>
          <div><dt>划归联营</dt><dd>{{money(r.allocated,currency,true)}}</dd></div>
          <div><dt>自营</dt><dd>{{money(r.amount-r.allocated,currency,true)}}</dd></div>
        </dl>
        <h3>{{r.date}} · 成交拆分</h3>
        <div v-if="r.assigned.length" class="surface grid-wrap">
          <table class="grid-table">
            <thead><tr><th>行号</th><th>柜号</th><th>合同</th><th>归属依据</th><th class="num">份额</th><th class="num">分摊额</th></tr></thead>
            <tbody><tr v-for="(row,i) in r.assigned" :key="i">
              <td>{{row.line}}</td><td>{{row.counter}}</td>
              <td><button type="button" class="stub-number" @click="jump.move('/hq/floor',{id:row.lease})">{{row.contract}}</button></td>
              <td>{{row.rule_id}}</td><td class="num">{{percent(row.share_bp)}}</td><td class="num">{{money(row.amount,currency)}}</td>
            </tr></tbody>
          </table>
        </div>
        <p v-else class="gloss">开票时没有划归联营的金额。</p>
        <h3>随日报签账</h3>
        <div class="surface grid-wrap" v-if="r.settlements.length">
          <table class="grid-table">
            <thead><tr><th>日报</th><th>原行</th><th>品名</th><th>柜号</th><th>签账</th><th class="num">净额</th></tr></thead>
            <tbody><tr v-for="(s,i) in r.settlements" :key="i">
              <td><button type="button" class="stub-number" @click="$emit('show',s.folio)">{{s.folio}}</button></td>
              <td>{{s.row_no}}</td><td>{{s.description}}</td><td>{{s.counter}}</td>
              <td><StateTag :terms="dailyState" :value="s.status"/></td><td class="num">{{money(s.net,currency)}}</td>
            </tr></tbody>
          </table>
        </div>
        <p class="gloss" v-else>暂无签账记录。</p>
      </template>
    </div>
  </Modal>
</template>
