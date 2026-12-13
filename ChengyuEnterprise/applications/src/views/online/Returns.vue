<script setup lang="ts">
import { ref } from 'vue'
import { useList } from '@/core/lists'
import { type Request,modes,stages } from '@/core/onlineCare'
import { storeName } from '@/core/station'
import { money,stamp } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'

const props=defineProps<{store:string}>()
defineEmits<{claim:[id:string];order:[id:string]}>()
const state=ref('')
const mode=ref('')
const owner=ref('')
const filters=()=>({store_id:props.store,state:state.value,mode:mode.value,owner:owner.value})
const feed=useList<Request>('online/returns',filters)
</script>

<template>
  <section class="surface">
    <div class="tools">
      <SearchInput v-model="feed.search.value" placeholder="售后单号、订单号或电话" @submit="feed.find"/>
      <select v-model="state" aria-label="售后状态">
        <option value="">全部状态</option>
        <option v-for="(s,key) in stages" :key :value="key">{{ s[0] }}</option>
      </select>
      <select v-model="mode" aria-label="退回方式">
        <option value="">全部方式</option>
        <option v-for="(s,key) in modes" :key :value="key">{{ s }}</option>
      </select>
      <input placeholder="受理人" v-model.trim="owner">
    </div>
    <RecordSet :source="feed" scroll v-slot="{items}" label="暂无线上售后" hint="从已交付的订单受理退货">
      <table class="grid-table">
        <thead><tr>
          <th>售后单 / 受理日期</th><th>原订单 / 门店</th><th>原因 / 方式</th><th>受理人</th>
          <th class="num">申请金额</th><th class="num">已退</th><th>状态</th><th class="stick">操作</th>
        </tr></thead>
        <tbody><tr v-for="c in items" :key="c.id" class="clickable" @click="$emit('claim',c.id)">
          <td><DocRef :code="c.id"/><span class="aux">{{ stamp(c.issued) }}</span></td>
          <td @click.stop><DocRef :code="c.order_id" link @open="$emit('order',c.order_id)"/>
            <span class="aux">{{ storeName(c.store_id) }}</span>
          </td>
          <td><span class="main-item">{{ c.reason }}</span><span class="aux">{{ modes[c.mode] }}</span></td>
          <td>{{ c.owner||'—' }}</td><td class="num">{{ money(c.requested,c.currency,true) }}</td>
          <td class="num">{{ money(c.settled,c.currency) }}</td><td><StateTag :value="c.state" :terms="stages"/></td>
          <td class="stick fit"><button class="btn-link">{{ c.completed?'查看':'办理' }}</button></td>
        </tr></tbody>
      </table>
    </RecordSet>
  </section>
</template>
