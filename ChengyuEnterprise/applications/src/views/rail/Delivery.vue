<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { stamp } from '@/core/format'
import { position, states, type Delivery } from '@/core/rail'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{change:[]}>()
const path='rail/cycles/'+props.id
const {data:batch,error,loading,refresh}=useRead<Delivery>(path,current())
const {reason,working,perform}=useAction()
const pending=ref(false)
const stop=ref(false)
const memo=ref('')
const checked=ref<number[]>([])
const rows=computed(()=>(batch.value?.rows||[]).filter(r=>!pending.value||waiting(r.state)))
const ordering=ref(false)
const list=computed(()=>ordering.value?[...rows.value].sort((a,b)=>a.coming-b.coming):rows.value)
function waiting(state:string){
  return state==='posted'||state==='waiting'
}
function settle(quit=false){
  perform(async()=>{
    const result=await issue<Delivery>(path+(quit?'/stop':'/confirm'),{
      addresses:checked.value,reason:memo.value,
    })
    stop.value=false
    checked.value=[]
    batch.value=result
    notify(quit?'已办理撤回':'已领取回条',
      '本批累计完成 '+result.sent+' 张，待领 '+result.held+' 张，未写入 '+result.failed+' 张')
    emit('change')
  },quit)
}
</script>

<template>
  <AsyncState :loading="loading" :error="error" @retry="refresh">
    <div class="stack" v-if="batch">
      <div class="actions">
        <h3>{{batch.id}}</h3><StateTag :terms="states" :value="batch.status"/>
        <span class="subtle">{{batch.operator}}　{{stamp(batch.started)}}　通道 {{batch.route.channel}}
         　{{batch.route.workers}} 路　{{batch.route.trace?'逐行校样':'整排 '+batch.route.bundle+' 张'}}</span>
        <span class="grow"/>
        <button class="btn-link" @click="refresh">重读</button>
      </div>
      <div class="row-tight">
        <span>完成 {{batch.sent}} / {{batch.total}}　待领 {{batch.held}}　未写入 {{batch.failed}}</span>
        <span class="grow"/>
        <label class="row-tight"><input type="checkbox" v-model="pending">只看未结</label>
        <label class="row-tight"><input type="checkbox" v-model="ordering">按实到顺序</label>
      </div>
      <div class="grid-wrap surface">
        <table class="grid-table small">
          <thead><tr><th>签位</th><th>序号 / 实到</th><th>排 / 位</th><th>货号</th><th>回条签面</th>
            <th>状态</th><th>说明</th><th>签收</th></tr></thead>
          <tbody><tr v-for="row in list" :key="row.ticket">
            <td><label class="row-tight">
              <input v-if="waiting(row.state)" v-model="checked" type="checkbox" :value="row.address">
              {{position(row.address)}}
            </label></td>
            <td>{{row.ordinal}} / {{row.coming}}</td><td>{{row.page}} / {{row.slot}}</td>
            <td>{{row.sku}}</td>
            <td>{{row.device?.title||'—'}}　{{row.device?.figure}}<p class="subtle">{{row.device?.sku}}</p></td>
            <td><StateTag :terms="states" :value="row.state"/></td>
            <td>{{row.memo}}</td><td>{{row.signature}}<p class="subtle">{{stamp(row.arrived)}}</p></td>
          </tr></tbody>
        </table>
        <p v-if="!list.length" class="tools subtle">暂无未结回条。</p>
      </div>
      <div class="actions">
        <p class="subtle" v-if="batch.stats">
          共 {{batch.stats.pages}} 排　已排字 {{batch.stats.emitted}}　待恢复 {{batch.stats.waits}}
          　占用峰值 {{batch.stats.greatest}}　已归还 {{batch.stats.retired}}
        </p>
        <span class="grow"/>
        <template v-if="batch.held">
          <button class="btn" :disabled="working" @click="stop=true">撤回{{checked.length?'选中项':'未结部分'}}</button>
          <button class="btn-primary" :disabled="working" @click="settle()">
            领取{{checked.length?checked.length+' 张':'本批回条'}}
          </button>
        </template>
      </div>
      <Modal v-if="stop" title="撤回送签" :subtitle="checked.length?'选中 '+checked.length+' 张':'本批未结部分'"
        submit="确认撤回" danger :pending="working" :error="reason" @close="stop=false" @submit="settle(true)">
        <label class="field"><span>撤回原因</span><textarea autofocus rows="2" v-model.trim="memo" required/></label>
      </Modal>
    </div>
  </AsyncState>
</template>
