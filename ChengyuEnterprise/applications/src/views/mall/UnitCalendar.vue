<script setup lang="ts">
import { ref } from 'vue'
import { current } from '@/core/district'
import { units, sqm, type Unit, type Calendar } from '@/core/mall'
import { percent } from '@/core/format'
import { useRead } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{unit:Unit;first:string;through:string}>()
defineEmits<{close:[];show:[id:string];reserve:[value:{unit:string;first:string;last:string;space:number}]}>()
const from=ref(props.first)
const to=ref(props.through)
const {data,error,loading,refresh}=useRead<Calendar>('mall/units/'+encodeURIComponent(props.unit.code),
  current(()=>({from:from.value,to:to.value})))
</script>

<template>
  <Modal :title="unit.code+' · '+unit.name" :subtitle="unit.floor+' · '+unit.zone+' · '+(units[unit.kind]||unit.kind)"
    size="lg" @close="$emit('close')">
    <div class="stack">
      <dl class="slip-rows">
        <dt>楼面负责人</dt><dd>{{unit.line_leader||'—'}}</dd>
        <dt>面积及面宽</dt><dd>{{sqm(unit.area)}} ㎡　{{unit.frontage?sqm(unit.frontage)+' m':''}}</dd>
        <dt>配套</dt><dd>{{unit.facilities.join('、')||'—'}}</dd>
      </dl>
      <div class="row-tight wrap">
        <label class="row-tight">自 <input v-model="from" type="date"></label>
        <label class="row-tight">至 <input v-model="to" type="date" :min="from"></label>
      </div>
      <AsyncState :loading="loading" :error="error" @retry="refresh">
        <div v-if="data" class="stack">
          <dl class="paper-band">
            <div><dt>全期可用</dt><dd>{{sqm(data.available)}} <span>㎡</span></dd></div>
            <div><dt>期间出租率</dt><dd>{{percent(data.occupied_bp)}}</dd></div>
            <div><dt>出租面积日</dt><dd>{{sqm(data.leased_area_days)}}</dd></div>
          </dl>
          <div class="surface grid-wrap">
            <table class="grid-table">
              <thead><tr><th>租赁期间</th><th>占用柜组</th><th class="num">占用 ㎡</th><th class="num">可用 ㎡</th></tr></thead>
              <tbody>
                <tr v-for="s in data.segments" :key="s.from">
                  <td>{{s.from}} 至 {{s.to}}<p class="subtle">{{s.days}} 天</p></td>
                  <td><p v-for="r in s.tenants" :key="r.id">
                    <button class="btn-link" @click="$emit('show',r.id)">{{r.title}} · {{sqm(r.area)}} ㎡</button>
                  </p><span v-if="!s.tenants.length">空置</span></td>
                  <td class="num">{{sqm(s.assigned)}}</td><td class="num">{{sqm(s.free)}}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </AsyncState>
    </div>
    <template #actions>
      <button class="btn-primary" v-if="data" :disabled="!data.available"
        @click="$emit('reserve',{unit:unit.code,first:from,last:to,space:data.available})">登记开柜</button>
    </template>
  </Modal>
</template>
