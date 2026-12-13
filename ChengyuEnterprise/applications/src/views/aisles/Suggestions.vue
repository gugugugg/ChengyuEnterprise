<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { useRead } from '@/core/lists'
import { current } from '@/core/district'
import { useJump } from '@/core/params'
import { currency } from '@/core/station'
import { money,numeric } from '@/core/format'
import { racks,type Suggestion,type Floor } from '@/core/aisles'
import type { Query } from '@/core/rpc'
import AsyncState from '@/shared/AsyncState.vue'
import NewMove from './NewMove.vue'

const props=defineProps<{query:Query;month:string}>()
const jump=useJump()
const separation=ref(4)
const slots=ref(8)
const cross=ref(false)
const same=ref(false)
const checked=ref<string[]>([])
const drafting=ref(false)
const {data,error,loading,refresh}=useRead<Suggestion>('floor/association',current(()=>({
  ...props.query,separation:separation.value,slots:slots.value,same:same.value,cross_display:cross.value,
})))
const floor=useRead<Floor>('floor',current())
const recommendations=computed(()=>data.value?.items.filter(r=>checked.value.includes(r.sku)))
const unmatched=computed(()=>data.value?.deferred.unmapped||0)
watch(data,()=>{checked.value=[]})
</script>

<template>
  <div class="tools">
    <label class="field-inline">相隔至少<input type="number" min="1" v-model.lazy="separation" style="width:5em">步</label>
    <label class="field-inline">本次最多<input type="number" min="1" v-model.lazy="slots" style="width:5em">品</label>
    <label class="row-tight"><input v-model="same" type="checkbox">同品类搭配</label>
    <label class="row-tight"><input v-model="cross" type="checkbox">允许跨区陈列</label>
    <button class="btn-primary" :disabled="!checked.length||!floor.data.value" @click="drafting=true">选入调架申请 · {{checked.length}}</button>
  </div>
  <AsyncState :loading :error @retry="refresh">
    <template v-if="data">
      <p class="pad subtle">本月按货号匹配 {{numeric(data.candidates)}} 个候选组合，另有 {{numeric(unmatched)}} 组缺少对应在架位置。已按空余排面预选 {{data.items.length}} 项调整。</p>
      <div class="grid-wrap" v-if="data.items.length">
        <table class="grid-table">
          <thead><tr><th>选</th><th>拟调商品</th><th>关联</th><th>货位</th><th>排面 × 进深</th>
            <th class="num">同购</th><th class="num">间隔步数</th><th class="num">关联毛利</th></tr></thead>
          <tbody><tr v-for="r in data.items" :key="r.sku">
            <td><input type="checkbox" v-model="checked" :value="r.sku" :aria-label="'采用 '+r.name"></td>
            <td><button class="btn-link" @click="jump.move('/hq/aisles',{sku:r.sku})">{{r.name}}</button>
              <p class="subtle">{{r.sku}}</p></td>
            <td>{{r.pair_name}}<p class="subtle">{{r.pair}}</p></td>
            <td>{{r.original}} → {{r.destination}}</td>
            <td>{{r.face}} × {{r.depth}}</td><td class="num">{{r.purchases}} 笔</td>
            <td class="num">{{r.distance}} → {{r.proposed_steps}}</td><td class="num">{{money(r.expected,currency)}}</td>
          </tr></tbody>
        </table>
      </div>
    </template>
  </AsyncState>
  <NewMove v-if="drafting" :fixtures="racks(floor.data.value)" :month :advice="recommendations" @close="drafting=false"
    @saved="jump.move('/hq/aisles',{view:'moves',proposal:$event})"/>
</template>
