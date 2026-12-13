<script setup lang="ts">
import { ref, watch } from 'vue'
import { ArrowLeft, ArrowRight, FileSearch } from 'lucide-vue-next'
import { current } from '@/core/district'
import { leaves, marks, serial as padded, type Card, type FullSlip } from '@/core/film'
import { money, qty, stamp } from '@/core/format'
import { useRead } from '@/core/lists'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import SlipData from '@/shared/SlipData.vue'
import Strip from './Strip.vue'

const props=defineProps<{volume:string;serial:number;total?:number;canOpenPage?:boolean}>()
const emit=defineEmits<{close:[];page:[number:number]}>()
const base='films/'+props.volume
const number=ref(props.serial)
const selected=ref('paper')
const {data:record,loading,error,refresh}=useRead<FullSlip>(()=>base+'/documents/'+number.value,current())
const related=useRead<{items:Card[]}>(base+'/references',current(()=>({
  reference:record.value?.parent||record.value?.reference,
})),()=>selected.value==='links'&&!!record.value?.card)
const classes:Record<string,string>={sku:'商品',member:'会员',account:'科目',sale:'收银',movement:'收发',
  invoice:'发票',shift:'班次',service:'客服',tender:'收单',voucher:'凭证'}
watch(record,item=>{
  if(item&&!item.card)selected.value='source'
})
function show(n:number) {
  number.value=n
  selected.value='paper'
}
</script>

<template>
  <Modal :title="record?.title||'调阅原件'" :subtitle="volume+'　/　'+padded(number)" size="lg" @close="emit('close')">
    <template #extra v-if="total">
      <button class="btn-icon" aria-label="上一张" :disabled="number<=1" @click="show(number-1)"><ArrowLeft :size="16"/></button>
      <button class="btn-icon" aria-label="下一张" :disabled="number>=total" @click="show(number+1)"><ArrowRight :size="16"/></button>
    </template>
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack" v-if="record">
        <div class="row-between wrap">
          <strong class="mono">{{record.reference}}</strong>
          <span>{{record.operator}}　·　{{stamp(record.occurred)}}</span>
          <strong class="num">{{money(record.amount,record.currency,true)}}</strong>
        </div>
        <nav class="tabs">
          <button v-if="record.card" :aria-pressed="selected==='paper'" @click="selected='paper'">放大件</button>
          <button :aria-pressed="selected==='source'" @click="selected='source'">业务原件</button>
          <button v-if="record.card" :aria-pressed="selected==='card'" @click="selected='card'">机内卡</button>
          <button :aria-pressed="selected==='links'" @click="selected='links'">参照与跟单</button>
        </nav>
        <Strip v-if="selected==='paper'&&record.text" :lines="record.text" :caption="record.caption"/>
        <SlipData v-if="selected==='source'" :data="record.payload" :unit="record.currency"/>
        <template v-if="selected==='card'&&record.card">
          <dl class="slip-rows">
            <dt>卷内编号</dt><dd>{{padded(record.card.number)}} · {{record.card.reference}}</dd>
            <dt>参照号</dt><dd>{{record.card.parent||'—'}}</dd>
            <dt>营业日</dt><dd>{{record.card.day}}</dd>
            <dt>发生时刻</dt><dd>{{record.card.issue_day}} {{record.card.time}}</dd>
            <dt>凭单金额</dt><dd>{{money(record.card.amount,record.currency,true)}}　含税 {{money(record.card.tax,record.currency,true)}}</dd>
            <dt>数量</dt><dd>{{qty(record.card.qty_milli)}}</dd>
            <dt>正文</dt><dd>{{record.card.lines}} 行　·　从字节 {{record.card.offset}} 起 {{record.card.bytes}} 字节</dd>
            <dt>附记</dt><dd>{{record.card.marks.map(m=>marks[m]).join('、')||'—'}}</dd>
          </dl>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>段</th><th>底片</th><th>栏</th><th>所在行</th><th>原件行</th><th>接续</th></tr></thead>
              <tbody>
                <tr v-for="part of record.frames" :key="part.frame">
                  <td>{{part.frame}}</td><td>{{part.leaf}}</td><td>{{part.lane}}</td>
                  <td>{{part.start_row}}</td><td>{{leaves(part.start_line,part.line_count)}}</td>
                  <td>{{part.resume?'承上 ':''}}{{part.next?'接下':'完'}}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
        <template v-if="selected==='links'">
          <div class="surface" v-if="record.card">
            <h3 class="section-heading row-tight"><FileSearch :size="17"/>相关凭单</h3>
            <AsyncState :loading="related.loading.value" :error="related.error.value" inline
              :empty="!related.data.value?.items.length" label="同一卷内未找到相关单据" @retry="related.refresh">
              <div class="body-line" v-for="row of related.data.value?.items" :key="row.number">
                <button class="stub-number" @click="show(row.number)">{{row.reference}}</button>
                <span class="gloss">{{row.day}}　第 {{row.leaf}} 页</span><span>{{money(row.amount,row.currency)}}</span>
              </div>
            </AsyncState>
          </div>
          <div class="grid-wrap" v-if="record.links.length">
            <table class="grid-table">
              <thead><tr><th>行</th><th>资料类别</th><th>参照号</th><th>名称或来源</th></tr></thead>
              <tbody>
                <tr v-for="(item,index) of record.links" :key="index">
                  <td>{{item.position||'—'}}</td><td>{{classes[item.kind]||item.kind}}</td>
                  <td class="mono">{{item.reference}}</td><td>{{item.label||'—'}}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="gloss">无附加关联。</p>
        </template>
      </div>
    </AsyncState>
    <template #actions v-if="record?.card&&canOpenPage">
      <button class="btn" @click="emit('page',record.card.leaf)">转到第 {{record.card.leaf}} 页</button>
    </template>
  </Modal>
</template>
