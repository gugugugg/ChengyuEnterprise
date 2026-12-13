<script setup lang="ts">
import { computed } from 'vue'
import { useJump } from '@/core/params'
import { currency } from '@/core/station'
import { numeric,percent,money,qty } from '@/core/format'
import type { Appraisal,Table } from '@/core/merchandise'
import Modal from '@/shared/Modal.vue'
import TrendChart from '@/shared/TrendChart.vue'

const props=defineProps<{item:Appraisal;month:string;periods:Table['periods']}>()
defineEmits<{close:[]}>()
const jump=useJump()
const weeks=computed(()=>props.periods.map((w,i)=>({label:w.from.slice(5),value:props.item.volume[i]})))
</script>

<template>
  <Modal :title="item.name" :subtitle="item.sku+' · '+item.brand+' · '+item.category+' · '+item.supplier"
    size="lg" @close="$emit('close')">
    <div class="stack">
      <dl class="paper-band dark">
        <div><dt>分组 / 评分</dt><dd>{{item.group}}<span>{{item.score}} 分</span></dd></div>
        <div><dt>贡献名次</dt><dd>{{item.position}}<span>/ {{numeric(item.sample_size)}}</span></dd></div>
        <div><dt>净销售</dt><dd>{{money(item.net,currency)}}</dd></div>
        <div><dt>毛利率</dt><dd>{{percent(item.margin_bp)}}</dd></div>
      </dl>
      <div class="attention-line"><b>{{item.choice_name}}</b>　{{item.description}}</div>
      <div class="form-grid">
        <dl class="stub-list">
          <dt>有销天数</dt><dd>{{item.active_days}}</dd>
          <dt>首末交易日</dt><dd>{{item.first_sale||'—'}} 至 {{item.last_sale||'—'}}</dd>
          <dt>交易小票</dt><dd>{{numeric(item.tickets)}}</dd>
          <dt>会员贡献额</dt><dd>{{money(item.member_sales,currency)}}</dd>
          <dt>退货额</dt><dd>{{money(item.refunds,currency)}} · {{percent(item.return_bp)}}</dd>
          <dt>日均销量</dt><dd>{{qty(item.per_day)}} {{item.unit}}</dd>
          <dt>周销量变异系数</dt><dd>{{percent(item.cv_bp)}}</dd>
        </dl>
        <dl class="stub-list">
          <dt>可售 / 在库</dt><dd>{{qty(item.available_milli)}} / {{qty(item.qty_milli)}}</dd>
          <dt>覆盖天数</dt><dd>{{numeric(item.cover)}}</dd>
          <dt>库存额</dt><dd>{{money(item.stock_value,currency)}}</dd>
          <dt>陈列位置</dt><dd>{{item.positions.join('、')||'—'}} {{item.locked?'· 固定':''}}</dd>
          <dt>排面</dt><dd>{{item.faces}} 面 · {{item.capacity}} {{item.unit}}</dd>
          <dt>面均净销售</dt><dd>{{money(item.sales_per_face,currency)}}</dd>
          <dt>面均毛利</dt><dd>{{money(item.margin_per_face,currency)}}</dd>
        </dl>
      </div>
      <TrendChart :series="weeks" :label="month+' 周销量'" metric="quantity" :height="170"/>
    </div>
    <template #actions>
      <button class="btn" @click="jump.move('/hq/aisles',{sku:item.sku})">查货架</button>
      <button class="btn-primary" @click="jump.move('/hq/baskets',{sku:item.sku,month})">查联购</button>
    </template>
  </Modal>
</template>
