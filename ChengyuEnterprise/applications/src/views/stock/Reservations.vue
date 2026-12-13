<script setup lang="ts">
import { ref } from 'vue'
import { Hourglass, Plus, RefreshCw } from 'lucide-vue-next'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import { entries } from '@/core/labels'
import { post } from '@/core/rpc'
import { depot } from '@/core/station'
import { qty, stamp } from '@/core/format'
import { notify } from '@/core/notices'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import Ask from '@/shared/Ask.vue'
import { depotForm, depotQuery } from './stock'
import { type Hold, channels, holdStates, holding } from './outbound'
import DispatchForm from './DispatchForm.vue'
import PickList from './PickList.vue'
import CompletePick from './CompletePick.vue'

const {read,consume} = useJump()
const state = ref(read('status'))
const reference = ref(read('ref'))
const channel = ref('')
const sku = ref('')
const creating = ref(Boolean(read('new')))
const clearing = ref(false)
const listing = ref('')
const operation = ref<{row:Hold;pick:boolean}>()
const feed = useList<Hold>('stock/reservations',()=>({
  ...depotQuery(),ref:reference.value,channel:channel.value,sku:sku.value,status:state.value,
}))

function close() {
  creating.value=false
  if (read('new')) consume('new')
}
function created(key:string) {
  reference.value = key
  channel.value = sku.value = ''
  state.value = 'held'
  close()
  feed.refresh()
}
async function expire() {
  const changed = await post<Hold[]>('stock/reservations/expire',depotForm())
  feed.refresh()
  notify('已释放 '+changed.length+' 条到期预留')
}
function clear() {
  state.value=sku.value=reference.value=channel.value=''
}
function saved() {
  operation.value=undefined
  feed.refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>预留与拣货</h1><p>{{ depot.name }}　·　按单据备货、出库与释放</p></div>
      <div class="actions">
        <button class="btn" @click="clearing=true"><Hourglass :size="16"/>释放到期预留</button>
        <button class="btn-primary" @click="creating=true"><Plus :size="17"/>新建预留</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!state" @click="state=''">全部预留</button>
        <button v-for="([label],key) in holdStates" :key="key" :aria-pressed="state===key" @click="state=String(key)">{{ label }}</button>
      </div>
      <div class="tools">
        <input v-model.trim="reference" placeholder="完整单据号" aria-label="完整单据号">
        <input v-model.trim="sku" placeholder="完整货号" aria-label="完整货号">
        <select v-model="channel" aria-label="预留渠道">
          <option value="">全部渠道</option>
          <option v-for="r in entries(channels)" :key="r.key" :value="r.key">{{ r.label }}</option>
        </select>
        <button class="btn-link" @click="clear">清除</button>
        <button class="btn-icon push" aria-label="刷新" @click="feed.refresh"><RefreshCw :size="16"/></button>
      </div>
      <RecordSet :source="feed" v-slot="{items}" scroll label="没有符合条件的预留">
        <table class="grid-table">
          <thead>
            <tr><th>单据号 / 渠道</th><th>商品</th><th class="num">原预留</th><th class="num">已出库</th><th class="num">已释放</th>
              <th class="num">待拣</th><th>到期时间</th><th>状态</th><th class="stick">操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td>
                <DocRef :code="r.ref" :link="r.status==='held'" @open="listing=r.ref"/>
                <span class="aux">{{ channels[r.channel] || r.channel }} · {{ stamp(r.created_at) }}</span>
              </td>
              <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }} · {{ r.unit }}</span></td>
              <td class="num">{{ qty(r.qty_milli) }}</td><td class="num">{{ qty(r.used_milli) }}</td>
              <td class="num">{{ qty(r.released_milli) }}</td><td class="num weight">{{ qty(holding(r)) }}</td>
              <td class="timestamp">{{ r.expires_at?stamp(r.expires_at):'长期' }}</td>
              <td><StateTag :value="r.status" :terms="holdStates"/></td>
              <td class="stick fit">
                <div class="row-buttons">
                  <template v-if="r.status==='held'">
                    <button class="btn-link" @click="listing=r.ref">拣货单</button>
                    <RouterLink v-if="r.channel==='web'" class="btn-link" :to="{path:'/warehouse/web',query:{id:r.ref}}">去履约</RouterLink>
                    <template v-else>
                      <button class="btn-link" @click="operation={row:r,pick:true}">出库</button>
                      <button class="btn-link" @click="operation={row:r,pick:false}">释放</button>
                    </template>
                  </template>
                  <RouterLink v-else-if="r.used_milli" class="btn-link" :to="{path:'/warehouse/movements',query:{ref:r.ref}}">出库流水</RouterLink>
                  <span v-else class="subtle">—</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <DispatchForm v-if="creating" reservation @created="created" @close="close"/>
    <Ask
      v-if="clearing" title="释放到期预留" :subtitle="depot.name" submit="确认释放"
      :operation="expire" @close="clearing=false"
    >
      <p>释放本仓截至当前已到期的全部预留，已出库部分不变。</p>
    </Ask>
    <CompletePick v-if="operation" v-bind="operation" @saved="saved" @close="operation=undefined"/>
    <PickList v-if="listing" :reference="listing" @close="listing=''"/>
  </main>
</template>
