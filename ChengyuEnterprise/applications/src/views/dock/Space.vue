<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { useJump } from '@/core/params'
import { useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { depot } from '@/core/station'
import { areas,ask,cube,dockScope,kilograms,percent,postDock,type Capacity,type Position } from '@/core/receiving'
import Modal from '@/shared/Modal.vue'
import Pager from '@/shared/Pager.vue'
import AsyncState from '@/shared/AsyncState.vue'
import ProductLookup from '@/shared/ProductLookup.vue'
import Cartons from './Cartons.vue'
import BinCard from '../stock/BinCard.vue'

const jump=useJump()
const sku=ref(jump.read('sku'))
const bin=ref('')
const page=ref(1)
const size=ref(40)
const area=ref('')
const section=ref('')
const using=ref('')
const full=ref(false)
const policy=ref<Position>()
const families=ref('')
const {perform,working,reason}=useAction()
const options=dockScope(()=>({
  area:area.value,sku:using.value,section:section.value,sort:full.value?'full':'',page:page.value,limit:size.value,
}))
const {data,error,loading,refresh}=useRead<Capacity>('inbound/capacity',options)
const focus=computed(()=>data.value?.areas.filter(l=>!area.value||area.value===l.area)||[])
const fields={depth:'深度 mm',width:'宽度 mm',height:'净高 mm',max_load:'限重 g',low:'最低温 ℃',high:'最高温 ℃',route:'拣货顺序'}
function edit(key:string) {
  perform(async()=>{
    const r=await ask<Position>('bins/'+key)
    policy.value=r
    families.value=r.allowed.join('、')
  })
}
function save(){
  perform(async()=>{
    const row=policy.value!
    await postDock('bins/'+row.code,{...row,allowed:families.value.split(/[、，,]/).map(s=>s.trim()).filter(Boolean)})
    notify('储位限制已保存',row.code)
    policy.value=undefined
    refresh()
  },true)
}
watch([area,using,section,size,full],()=>page.value=1)
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>箱规与库容</h1><p>{{depot.name}}　/　外箱实测、温层和上架限制</p></div>
      <div class="actions">
        <button class="btn" @click="refresh()"><RefreshCw :size="16"/>刷新</button>
        <RouterLink class="btn" to="/warehouse/bins">货位管理</RouterLink>
        <RouterLink class="btn-primary" to="/warehouse/dock">到货月台</RouterLink>
      </div>
    </header>
    <div class="surface">
      <div class="paper-control">
        <b>查箱规</b>
        <div class="product"><ProductLookup all repeated placeholder="搜索商品，登记箱规或试算装托" @select="sku=$event.sku"/></div>
        <span class="grow"/>
        <span class="subtle">库存及预占随上架和移位更新</span>
      </div>
      <div class="tools">
        <select v-model="area" aria-label="库区温层">
          <option value="">全部温层</option><option v-for="(name,k) in areas" :key="k" :value="k">{{name}}</option>
        </select>
        <input v-model.trim="section" type="search" aria-label="货位前缀" placeholder="货位前缀">
        <input v-model.trim="using" type="search" aria-label="在库货号" placeholder="按在库货号筛选明细">
        <label class="row-tight"><input type="checkbox" v-model="full">占用率从高到低</label>
      </div>
      <AsyncState :error :loading @retry="refresh">
        <div class="grid-wrap"><table class="grid-table">
          <thead><tr><th>温层</th><th class="num">货位</th><th class="num">在用</th>
            <th class="num">设计容积 m³</th><th class="num">已承诺 m³</th><th class="num">可用 m³</th>
            <th class="num">可用载重 kg</th></tr></thead>
          <tbody><tr v-for="r in focus" :key="r.area">
            <td><button class="btn-link" @click="area=r.area">{{areas[r.area]||r.area}}</button></td>
            <td class="num">{{r.bins}}</td><td class="num">{{r.open}}</td><td class="num">{{cube(r.capacity)}}</td>
            <td class="num">{{cube(r.committed)}}</td><td class="num"><b>{{cube(r.space_left)}}</b></td>
            <td class="num">{{kilograms(r.weight_left)}}</td>
          </tr></tbody>
        </table></div>
      </AsyncState>
    </div>
    <div class="surface">
      <div class="paper-control"><b>储位明细</b><span class="subtle">实物库容按箱规折算</span></div>
      <AsyncState :empty="!data?.items.length" :loading :error @retry="refresh">
        <div class="grid-wrap"><table class="grid-table">
          <thead><tr><th>库位</th><th>状态</th><th>固定货号</th><th class="num">品种 / 批次</th><th class="num">占用率</th>
            <th class="num">预占 m³</th><th class="num">可用 m³</th><th class="num">载重余量 kg</th><th/></tr></thead>
          <tbody><tr v-for="r in data?.items" :key="r.code">
            <td><button class="btn-link" @click="bin=r.code">{{r.code}}</button>
              <p class="subtle">{{areas[r.area]}} · 顺序 {{r.route}}</p></td>
            <td>{{r.status==='open'?'在用':'暂停'}}</td>
            <td><button class="btn-link" v-if="r.fixed" @click="sku=r.fixed">{{r.fixed}}</button><span v-else>—</span></td>
            <td class="num">{{r.items}} / {{r.batches}}</td>
            <td class="num"><b>{{percent(r.used_bp)}}</b></td><td class="num">{{cube(r.committed)}}</td>
            <td class="num">{{cube(r.space_left)}}</td><td class="num">{{kilograms(r.weight_left)}}</td>
            <td><button class="btn-link" @click="edit(r.code)">设置限制</button></td>
          </tr></tbody>
        </table></div>
        <Pager v-model="page" v-model:size="size" :total="data?.total||0" unit="个货位"/>
      </AsyncState>
    </div>
    <Modal v-if="policy" title="储位限制" :subtitle="depot.name+'　'+policy.code" size="lg" submit="保存"
      :pending="working" :error="reason" @close="policy=undefined" @submit="save">
      <div class="form-grid three">
        <label class="field" v-for="(label,k) in fields" :key="k">
          <span>{{label}}</span><input type="number" v-model.number="policy[k]" required>
        </label>
        <label class="field"><span>固定货号</span><input v-model.trim="policy.fixed"></label>
        <label class="row-tight"><input type="checkbox" v-model="policy.block_mixing" :true-value="1" :false-value="0">同位同批</label>
        <label class="field span-all"><span>接收包装类别</span>
          <input v-model.trim="families" placeholder="多个类别以顿号分开，留空不限">
        </label>
      </div>
    </Modal>
    <Cartons v-if="sku" :sku @close="sku=''" @saved="refresh"/>
    <BinCard v-if="bin" :code="bin" @close="bin=''" @changed="refresh"/>
  </section>
</template>

<style scoped>
.product { width: min(450px,100%) }
</style>
