<script setup lang="ts">
import { ref } from 'vue'
import { useList,useRead } from '@/core/lists'
import { current } from '@/core/district'
import { stamp } from '@/core/format'
import { today } from '@/core/station'
import type { Availability } from '@/core/merchandise'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'

defineEmits<{detail:[key:string]}>()
const date=ref(today.value)
const sku=ref('')
const active=ref('')
const item=ref<Availability>()
const list=useList<Availability>('range',current(()=>({date:date.value,active:active.value,sku:sku.value})))
const {data,loading,error,refresh}=useRead<Availability[]>(()=>'range/'+item.value?.sku+'/history',current(),()=>!!item.value)
</script>

<template>
  <div class="tools">
    <label class="field-inline">在售日<input type="date" v-model="date"></label>
    <input aria-label="查询货号" v-model.trim.lazy="sku" placeholder="指定货号">
    <select aria-label="生效意见" v-model="active">
      <option value="">全部意见</option><option value="0">本店停售</option><option value="1">恢复销售</option>
    </select>
    <button class="btn" @click="list.refresh">查询</button>
  </div>
  <RecordSet :source="list" label="当日没有单独执行的门店意见" hint="该表登记从月评下达的门店退市和恢复销售意见。">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr><th>商品</th><th>执行</th><th>生效日</th><th>缘由</th><th>来源</th><th>签批人</th></tr></thead>
        <tbody><tr v-for="r in items" :key="r.sku">
          <td><button class="btn-link" @click="item=r">{{r.name}}</button><p class="subtle">{{r.sku}}</p></td>
          <td>{{r.active?'恢复销售':'本店停售'}}</td><td>{{r.effective}}</td>
          <td>{{r.reason}}</td><td><button class="btn-link" @click="$emit('detail',r.origin)">{{r.origin}}</button></td>
          <td>{{r.approver}}<p class="subtle">{{stamp(r.confirmed)}}</p></td>
        </tr></tbody>
      </table>
    </template>
  </RecordSet>
  <Modal v-if="item" :title="item.name+' · 进退市记录'" :subtitle="item.sku" @close="item=undefined">
    <AsyncState :loading :error @retry="refresh">
      <div class="stack">
        <div v-for="r in data" :key="r.origin" class="surface pad stack">
          <div class="actions"><b>{{r.effective}}　{{r.active?'恢复销售':'本店停售'}}</b>
            <button class="btn-link" @click="$emit('detail',r.origin)">{{r.title}}</button></div>
          <p>{{r.reason}}</p>
          <small class="subtle">{{r.approver}} · {{stamp(r.confirmed)}}</small>
        </div>
      </div>
    </AsyncState>
  </Modal>
</template>
