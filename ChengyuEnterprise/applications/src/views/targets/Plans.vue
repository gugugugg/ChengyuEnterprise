<script setup lang="ts">
import { ref } from 'vue'
import { Plus, RefreshCw, Users } from 'lucide-vue-next'
import { current, shortName } from '@/core/district'
import { useRead, useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { stamp } from '@/core/format'
import { stages, targetText, type Options, type Candidate } from '@/core/targets'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import Draft from './Draft.vue'
import PlanCard from './PlanCard.vue'

const jump=useJump()
const id=ref(jump.read('id'))
const month=ref('')
const stage=ref('')
const branch=ref('')
const creating=ref(false)
const {data:dictionary,loading,error,refresh}=useRead<Options>('targets/options',current())
const list=useList<Candidate>('targets',current(()=>({
  month:month.value,stage:stage.value,branch:branch.value,
})))
function inspect(value:string){
  creating.value=false
  id.value=value
  list.refresh()
}
function meet(key:string){
  jump.move('/hq/morning',{id:key})
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>营业目标</h1><p>营运计划岗　/　按门店、品类和营业日分解</p></div>
      <div class="actions">
        <button class="btn" @click="list.refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="meet('')"><Users :size="16"/>经营晨会</button>
        <button class="btn-primary" @click="creating=true" :disabled="!dictionary"><Plus :size="16"/>拟定计划</button>
      </div>
    </header>
    <div class="surface">
      <div class="tools">
        <SearchInput v-model="list.search.value" placeholder="计划名称或标题" @submit="list.find"/>
        <label class="field-inline">营业月<input type="month" v-model="month"></label>
        <ShopSelect v-model="branch" label="适用门店" empty="全部门店"/>
        <select v-model="stage" aria-label="计划状态"><option value="">全部状态</option>
          <option v-for="([name],k) in stages" :value="k" :key="k">{{name}}</option>
        </select>
      </div>
      <AsyncState :loading :error @retry="refresh">
        <RecordSet v-if="dictionary" :source="list" label="没有符合条件的营业目标" hint="可拟定新计划，或从集团月度预算接收指标。">
          <template #default="{items}">
            <table class="grid-table">
              <thead><tr><th>计划名称</th><th>营业期间</th><th>指标与门店</th><th>编制人</th><th>状态</th><th>操作</th></tr></thead>
              <tbody>
                <tr v-for="r in items" :key="r.id">
                  <td><button class="btn-link" @click="id=r.id">{{r.name}}</button><p class="subtle">{{r.id}} · 第 {{r.version}} 版</p></td>
                  <td>{{r.starts}} 至 {{r.ends}}<p class="subtle">{{r.source||'门店自编'}} · {{r.currency}}</p></td>
                  <td class="aims">{{targetText(r,dictionary.metrics)}}<p class="subtle">{{r.stores.map(shortName).join('、')}}</p></td>
                  <td>{{r.author}}<p class="subtle">{{stamp(r.created)}}</p></td>
                  <td><StateTag :terms="stages" :value="r.stage"/></td>
                  <td><div class="actions">
                    <button class="btn btn-small" @click="id=r.id">计划书</button>
                    <button class="btn-link" @click="meet(r.id)">查看实绩</button>
                  </div></td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </AsyncState>
    </div>
    <template v-if="dictionary">
      <Draft v-if="creating" :dictionary @close="creating=false" @saved="inspect"/>
      <PlanCard v-if="id" :key="id" :id :dictionary @close="id=''" @saved="inspect" @meet="meet" @change="list.refresh"/>
    </template>
  </section>
</template>

<style scoped>
.aims { min-width: 13em; max-width: 25em; white-space: normal }
</style>
