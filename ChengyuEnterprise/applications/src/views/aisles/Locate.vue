<script setup lang="ts">
import { current } from '@/core/district'
import { useRead,useList } from '@/core/lists'
import { money } from '@/core/format'
import { currency } from '@/core/station'
import type { Position,Item } from '@/core/aisles'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'

const props=defineProps<{sku:string;date:string}>()
defineEmits<{close:[];inspect:[code:string]}>()
const {data,loading,error,refresh}=useRead<Position>('floor/find',current(()=>({sku:props.sku,date:props.date})))
const list=useList<Item>('floor/history',current(()=>({sku:props.sku})))
</script>

<template>
  <Modal size="lg" :title="data?.product.name||sku" :subtitle="sku+' · '+date" @close="$emit('close')">
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="data">
        <dl class="paper-band">
          <div><dt>现行价格 · {{currency}}</dt><dd>{{money(data.product.price,currency)}}</dd></div>
          <div><dt>陈列位置</dt><dd>{{data.items.length}}</dd></div>
          <div><dt>在用排面</dt><dd>{{data.facing}}</dd></div>
          <div><dt>陈列量</dt><dd>{{data.units}}<span>{{data.product.unit}}</span></dd></div>
        </dl>
        <div class="surface pad actions" v-for="r in data.items" :key="r.id">
          <strong>{{r.fixture}} · {{r.description}}</strong><span class="subtle">{{r.floor}}　{{r.area}} / {{r.address}}</span>
          <span class="grow"/>{{r.face}} 面 × {{r.depth}}
          <button class="btn btn-small" @click="$emit('inspect',r.fixture)">到货架</button>
        </div>
        <p class="attention-line" v-if="!data.items.length">当日未安排陈列</p>
        <h3>陈列沿革</h3>
        <RecordSet :source="list" compact>
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>货位</th><th>起日</th><th>止日</th><th>排面 × 进深</th><th>办理依据</th><th>登记人</th></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td>{{r.fixture}}</td><td>{{r.since}}</td><td>{{r.through||'长期'}}</td>
                <td>{{r.face}} × {{r.depth}} {{r.pinned?'· 固定':''}}</td>
                <td>{{r.origin}}<p class="subtle">{{r.batch}}</p></td><td>{{r.editor}}</td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </div>
    </AsyncState>
  </Modal>
</template>
