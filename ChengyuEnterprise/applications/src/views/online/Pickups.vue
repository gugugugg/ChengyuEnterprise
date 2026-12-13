<script setup lang="ts">
import { ref } from 'vue'
import { useList } from '@/core/lists'
import { collectStates,type Pickup } from '@/core/commerce'
import { storeName } from '@/core/station'
import { money,stamp } from '@/core/format'
import DocRef from '@/shared/DocRef.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'

const props=defineProps<{store:string}>()
defineEmits<{open:[id:string,next?:string]}>()
const state=ref('waiting')
const point=ref('')
const overdue=ref(false)
const feed=useList<Pickup>('online/pickups',()=>({
  store_id:props.store,status:state.value,point:point.value,overdue:overdue.value,
}))
</script>

<template>
  <section class="surface">
    <div class="tools">
      <SearchInput v-model="feed.search.value" placeholder="订单号、提货人、电话或货位" @submit="feed.find"/>
      <select aria-label="领取状态" v-model="state" @change="overdue=false">
        <option value="">全部状态</option><option value="waiting">待提货</option><option value="collected">已领取</option>
      </select>
      <label class="field-inline">自提点<input v-model.trim="point"></label>
      <label class="row-tight"><input type="checkbox" v-model="overdue" @change="state='waiting'">超期待提</label>
    </div>
    <RecordSet :source="feed" scroll v-slot="{items}" label="暂无自提包裹" hint="自提订单出库后在此办理交付">
      <table class="grid-table">
        <thead><tr>
          <th>订单编号</th><th>预留姓名 / 电话</th><th>自提点 / 货位</th><th>到货 / 截止</th>
          <th class="num">应收</th><th>状态</th><th class="stick">操作</th>
        </tr></thead>
        <tbody><tr v-for="o in items" :key="o.order_id" class="clickable" @click="$emit('open',o.order_id)">
          <td><DocRef :code="o.order_id"/><span class="aux">{{ storeName(o.store_id) }}</span></td>
          <td>{{ o.owner }}<span class="aux">{{ o.notify_to }}</span></td>
          <td>{{ o.point }}<span class="aux">{{ o.shelf }}</span></td>
          <td>{{ stamp(o.available_at) }}<span class="aux">{{ stamp(o.due_at) }}</span></td>
          <td class="num">{{ money(o.net,o.currency,true) }}</td>
          <td><StateTag :value="o.status" :terms="collectStates"/><span class="aux">{{ o.collector }}</span></td>
          <td class="stick fit"><div class="row-buttons">
            <template v-if="o.status==='waiting'">
              <button class="btn-link" @click.stop="$emit('open',o.order_id,'point')">移位</button>
              <button class="btn-link" @click.stop="$emit('open',o.order_id,'complete')">办理自提</button>
            </template>
            <button v-else class="btn-link">查看</button>
          </div></td>
        </tr></tbody>
      </table>
    </RecordSet>
  </section>
</template>
