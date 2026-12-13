<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { current,issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { notify,useAction } from '@/core/notices'
import { qty,numeric } from '@/core/format'
import type { Fixture,Display,Rack } from '@/core/aisles'
import AsyncState from '@/shared/AsyncState.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Modal from '@/shared/Modal.vue'
import Place from './Place.vue'
import Patrol from './Patrol.vue'

const props=defineProps<{code:string;date:string;fixtures:Fixture[]}>()
const emit=defineEmits<{close:[];history:[sku:string];changed:[];checked:[batch:string]}>()
const action=ref('')
const selected=shallowRef<Display>()
const end=ref(props.date)
const query=ref('')
const scan=ref<string[]>([])
const {data,loading,error,refresh}=useRead<Rack>(()=>'floor/fixtures/'+props.code,current(()=>({date:props.date})))
const {working,reason,perform}=useAction()
const rows=computed(()=>data.value?.items.filter(r=>[r.name,r.sku,r.barcode,r.brand].some(s=>s?.includes(query.value.trim())))||[])
function edit(kind:string,r?:Display){
  selected.value=r
  reason.value=''
  action.value=kind
}
function done(){
  action.value=''
  scan.value=[]
  refresh()
  emit('changed')
}
function remove(){
  perform(async()=>{
    await issue('floor/placements/'+selected.value!.id+'/remove',{effective:end.value})
    notify('已办理撤架',selected.value!.name)
    done()
  },true)
}
</script>

<template>
  <Modal size="xl" :title="code+' · '+(data?.name||'陈列清单')" :subtitle="date+' · '+(data?.location||'')" @close="emit('close')">
    <AsyncState :loading :error @retry="refresh">
      <div v-if="data" class="stack">
        <div class="actions">
          <SearchInput v-model="query" placeholder="查找架上商品"/>
          <span class="subtle">{{data.variety}} 品 · 已用 {{data.facing}} 面 · 余 {{data.remaining}} 面</span>
          <span class="grow"/>
          <button class="btn" @click="edit('add')">商品上架</button>
          <button class="btn-primary" @click="edit('check')">巡架点数{{scan.length?' · '+scan.length:''}}</button>
        </div>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr>
              <th>选</th><th>商品</th><th>开始日期</th><th>陈列</th><th class="num">计划量</th>
              <th class="num">仓库可供</th><th class="num">折算排面</th><th>操作</th>
            </tr></thead>
            <tbody>
              <tr v-for="r in rows" :key="r.id">
                <td><input type="checkbox" v-model="scan" :value="r.sku" :aria-label="'点数 '+r.name"></td>
                <td><button class="btn-link" @click="emit('history',r.sku)">{{r.name}}</button>
                  <p class="subtle">{{r.sku}}　{{r.barcode}}</p></td>
                <td>{{r.since}}<p class="subtle">{{r.origin}}</p></td>
                <td>{{r.face}} 面 × {{r.depth}}<b v-if="r.pinned"> · 固定</b></td>
                <td class="num">{{numeric(r.units)}} {{r.unit}}</td>
                <td class="num">{{qty(r.available_milli)}}</td><td class="num">{{r.available_faces}}</td>
                <td><div class="actions">
                  <button class="btn-link" @click="edit('edit',r)">调整</button>
                  <button class="btn-link" @click="edit('remove',r)">撤架</button>
                </div></td>
              </tr>
            </tbody>
          </table>
          <p class="pad subtle" v-if="!rows.length">该货架下没有符合条件的商品。</p>
        </div>
      </div>
    </AsyncState>
  </Modal>
  <Place v-if="action==='add'||action==='edit'" :code :date :display="selected" @close="action=''" @saved="done"/>
  <Patrol v-if="action==='check'&&data" :record="data" :fixtures :selection="scan" @close="action=''" @saved="emit('checked',$event)"/>
  <Modal v-if="action==='remove'" title="撤销陈列" :subtitle="selected?.name+' · '+code" submit="确认撤架" size="sm"
    :pending="working" :error="reason" @close="action=''" @submit="remove">
    <label class="field"><span>从哪天起撤架</span><input type="date" v-model="end" required></label>
  </Modal>
</template>
