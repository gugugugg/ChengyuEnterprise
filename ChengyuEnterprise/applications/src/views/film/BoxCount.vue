<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import type { Box, StockCheck } from '@/core/film'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

interface CheckRow {
  slot:number
  expected?:string
  placed?:string
  status:string
  comment:string
}
interface Results extends StockCheck {items:CheckRow[]}
const props=defineProps<{box:Box;previous?:string}>()
const emit=defineEmits<{close:[];refresh:[]}>()
const original=new Map(props.box.items.map(r=>[r.slot,r]))
const checklist=ref(Array.from({length:props.box.current_limit},(_,index)=>({
  slot:index+1,volume:'',memo:'',expected:original.get(index+1),
})))
const {data:old,loading,error,refresh}=useRead<Results>(()=>'film-counts/'+props.previous,current(),()=>!!props.previous)
const inspected=ref<Results>()
const notes=ref('')
const results=computed(()=>old.value||inspected.value)
const {perform,working,reason}=useAction()
const names:Record<string,string>={extra:'账外卷袋',issued:'有借卷卡',named:'相符',misplaced:'错位',missing:'未见原卷'}
function count() {
  perform(async()=>{
    const preview=!inspected.value
    const items=checklist.value.map(({slot,volume,memo})=>({slot,volume:volume||null,memo}))
    const reply=await issue<Results>('film-boxes/'+props.box.id+'/count',{items,notes:notes.value,preview})
    if(preview) inspected.value=reply
    else {
      notify('清点单已存档',reply.id)
      emit('refresh')
      emit('close')
    }
  },true)
}
</script>

<template>
  <Modal :title="previous?'柜内清点单':'实点卷袋'" :subtitle="box.title+' · '+(previous||box.location)" size="lg"
    :submit="previous?undefined:inspected?'签收清点单':'比对实存'" :pending="working" :error="reason" @submit="count" @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack" v-if="results">
        <dl class="paper-band dark">
          <div><dt>应有</dt><dd>{{results.expected}}</dd></div>
          <div><dt>实点</dt><dd>{{results.counted}}</dd></div>
          <div><dt>外借</dt><dd>{{results.issued}}</dd></div>
          <div><dt>需查</dt><dd>{{results.extra+results.missing+results.misplaced}}</dd></div>
        </dl>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>格</th><th>应有卷号</th><th>实存卷号</th><th>清点结果</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="item in results.items" :key="item.slot">
                <td>{{item.slot}}</td><td class="mono">{{item.expected||'—'}}</td><td class="mono">{{item.placed||'—'}}</td>
                <td :class="['issued','named'].includes(item.status)?'success':'danger'">{{names[item.status]}}</td>
                <td>{{item.comment||'—'}}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="gloss">{{previous?results.notes:notes}}</p>
      </div>
      <div class="stack" v-else>
        <p class="gloss">逐格录入袋面编号。空格和外借留白，逐格注明未归还或错放情况。</p>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>格</th><th>账页登记</th><th>实际卷号</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="row in checklist" :key="row.slot">
                <td>{{row.slot}}</td>
                <td>
                  <strong v-if="row.expected" class="mono">{{row.expected.id}}</strong>
                  <span v-else>—</span>
                  <span v-if="row.expected?.ticket" class="aux">{{row.expected.borrower}} 借出</span>
                </td>
                <td><input v-model.trim="row.volume" :aria-label="'第 '+row.slot+' 格实存卷号'" autocomplete="off"></td>
                <td><input v-model.trim="row.memo" :aria-label="'第 '+row.slot+' 格说明'"></td>
              </tr>
            </tbody>
          </table>
        </div>
        <label class="field"><span>清点备注</span><input v-model.trim="notes"></label>
      </div>
    </AsyncState>
    <template #leading v-if="inspected&&!previous">
      <button type="button" class="btn-link" @click="inspected=undefined">继续抄录</button>
    </template>
  </Modal>
</template>

<style scoped>
td input { min-width:160px }
</style>
