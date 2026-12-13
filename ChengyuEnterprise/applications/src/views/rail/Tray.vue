<script setup lang="ts">
import { ref } from 'vue'
import { current } from '@/core/district'
import { useList } from '@/core/lists'
import { position, states, type Ticket } from '@/core/rail'
import { stamp } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{panel:string}>()
const emit=defineEmits<{open:[string];selected:[string]}>()
const view=ref('due')
const sku=ref('')
const address=ref('')
const booklet=ref('')
const list=useList<Ticket>('rail/replies',current(()=>({
  panel:props.panel,booklet:booklet.value,address:address.value,sku:sku.value,
  state:view.value==='due'?'':view.value,due:view.value==='due'?1:undefined,
})))
function open(r:Ticket){
  emit('selected',r.cycle)
  emit('open',r.booklet)
}
defineExpose({refresh:list.refresh})
</script>

<template>
  <div class="tools">
    <select v-model="view" aria-label="回条状态">
      <option value="due">所有未结</option>
      <option value="">全部回条</option>
      <option v-for="s in ['waiting','posted','failed','written','cancelled']" :key="s" :value="s">{{states[s][0]}}</option>
    </select>
    <input v-model.trim.lazy="sku" size="13" placeholder="货号" aria-label="货号">
    <input v-model.trim.lazy="address" size="10" placeholder="签位" aria-label="签位">
    <input v-model.trim.lazy="booklet" placeholder="编版号" aria-label="编版号">
    <button class="btn" @click="list.refresh()">调阅</button>
  </div>
  <RecordSet :source="list" label="没有对应的回条">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr><th>回条</th><th>控制盒</th><th>签位</th><th>货号</th><th>下发</th>
          <th>签收</th><th>状态</th><th>说明</th><th/></tr></thead>
        <tbody><tr v-for="r in items" :key="r.ticket">
          <td><button class="btn-link" @click="open(r)">{{r.ticket}}</button><p class="subtle">{{r.booklet}}</p></td>
          <td>{{r.panel}}</td><td>{{position(r.address)}}</td><td>{{r.sku}}</td><td>{{stamp(r.issued)}}</td>
          <td>{{stamp(r.arrived)}}　{{r.signature}}</td>
          <td><StateTag :terms="states" :value="r.state"/></td><td>{{r.memo}}</td>
          <td><button class="btn-link" @click="open(r)">调阅批次</button></td>
        </tr></tbody>
      </table>
    </template>
  </RecordSet>
</template>
