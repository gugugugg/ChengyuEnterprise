<script setup lang="ts">
import { ref, computed } from 'vue'
import { money } from '@/core/format'
import { measures, position, remarks, type Preview } from '@/core/rail'
import Placard from './Placard.vue'

const props=defineProps<{doc:Preview}>()
const index=ref(0)
const sample=computed(()=>props.doc.items[index.value]||props.doc.items[0])
</script>

<template>
  <div class="stack">
    <div class="row-tight">
      <h3>{{doc.panel}} · 第 {{doc.generation}} 版</h3>
      <span>{{doc.day}}　{{doc.pieces}} 张　{{doc.articles}} 种商品</span>
      <span class="grow"/>
      <span>变更 {{doc.changed}}　换价 {{doc.price_changes}}</span>
    </div>
    <p v-if="doc.low.length" class="warning">低电量签位 {{doc.low.join('、')}}</p>
    <p v-if="doc.missing.length" class="warning">未接入本排 {{doc.missing.join('、')}}</p>
    <div class="samples" v-if="sample">
      <div>
        <b>{{position(sample.address)}} · {{sample.article}}</b>
        <p class="subtle">{{sample.sku}}　{{sample.source}}</p>
        <p class="subtle">价目 {{money(sample.listed,doc.currency)}}　折合 {{money(sample.expected,doc.currency)}}</p>
      </div>
      <div><p class="subtle">当前实显</p><Placard :screen="sample.previous"/></div>
      <div><p class="subtle">送审签样</p><Placard :screen="sample.image"/></div>
    </div>
    <div v-if="sample" class="surface grid-wrap sample-list">
      <table class="grid-table small">
        <thead><tr><th>签位</th><th>货号</th><th>印字</th><th>单位</th><th class="num">价目</th>
          <th class="num">原签</th><th class="num">新签</th><th>变更项</th></tr></thead>
        <tbody><tr v-for="(item,i) in doc.items" :key="i" :class="{picked:item===sample}">
          <td><button class="btn-link" type="button" @click="index=i">{{position(item.address)}}</button></td>
          <td>{{item.sku}}</td><td>{{item.image.title}}</td><td>{{measures[item.image.unit]}}</td>
          <td class="num">{{money(item.listed,doc.currency)}}</td>
          <td class="num">{{money(item.previous?.price,doc.currency)}}</td>
          <td class="num">{{item.image.visible?money(item.image.price,doc.currency):'摘牌'}}</td>
          <td>{{remarks(item.changed)||'—'}}</td>
        </tr></tbody>
      </table>
    </div>
    <p class="subtle" v-else>当前条件没有要编制的价签。</p>
  </div>
</template>

<style scoped>
.samples { display:grid;grid-template-columns:1fr 1fr 1fr;gap:20px;align-items:center }
.samples p { margin:5px 0 }
.sample-list { max-height:34vh;overflow:auto }
.picked { background:var(--mist) }
.warning { color:var(--copper-dark) }
@media(max-width:820px) { .samples { grid-template-columns:1fr 1fr }.samples>div:first-child { grid-column:1/-1 } }
</style>
