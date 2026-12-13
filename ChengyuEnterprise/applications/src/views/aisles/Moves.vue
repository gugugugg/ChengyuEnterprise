<script setup lang="ts">
import { ref } from 'vue'
import { Plus } from 'lucide-vue-next'
import { current } from '@/core/district'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { stamp } from '@/core/format'
import { proposals,type Fixture,type Adjustment } from '@/core/aisles'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import NewMove from './NewMove.vue'
import ProposalCard from './ProposalCard.vue'

defineProps<{fixtures:Fixture[]}>()
const emit=defineEmits<{changed:[]}>()
const jump=useJump()
const id=ref(jump.read('proposal'))
const drafting=ref(false)
const stage=ref('')
const list=useList<Adjustment>('floor/proposals',current(()=>({stage:stage.value})))
function filed(key:string){
  drafting.value=false
  id.value=key
  list.refresh()
}
function update(){
  list.refresh()
  emit('changed')
}
</script>

<template>
  <div class="surface">
    <header class="desk-title">
      <h2>调架申请与跟踪</h2>
      <div class="actions">
        <select v-model="stage" aria-label="审批阶段"><option value="">全部阶段</option>
          <option v-for="([text],k) in proposals" :key="k" :value="k">{{text}}</option>
        </select>
        <button class="btn-primary" @click="drafting=true"><Plus :size="16"/>调架申请</button>
      </div>
    </header>
    <RecordSet :source="list" label="尚无调架单" hint="可指定商品和货位，或从联购分析取得建议。">
      <template #default="{items}">
        <table class="grid-table">
          <thead><tr><th>调架单</th><th>生效日</th><th>样本期间</th><th>经办人</th><th>签发人</th><th>阶段</th><th>操作</th></tr></thead>
          <tbody><tr v-for="r in items" :key="r.id">
            <td><button class="btn-link" @click="id=r.id">{{r.title}}</button><p class="subtle">{{r.id}}</p></td>
            <td>{{r.effective}}</td><td>{{r.sample_start}} 至 {{r.sample_end}}</td>
            <td>{{r.author}}<p class="subtle">{{stamp(r.created)}}</p></td>
            <td>{{r.signer||'—'}}<p v-if="r.decided" class="subtle">{{stamp(r.decided)}}</p></td>
            <td><StateTag :terms="proposals" :value="r.stage"/></td>
            <td><button class="btn btn-small" @click="id=r.id">{{r.stage==='confirmed'?'复盘':'查看'}}</button></td>
          </tr></tbody>
        </table>
      </template>
    </RecordSet>
  </div>
  <NewMove v-if="drafting" :fixtures @close="drafting=false" @saved="filed"/>
  <ProposalCard v-if="id" :id :fixtures @close="id=''" @changed="update"/>
</template>
