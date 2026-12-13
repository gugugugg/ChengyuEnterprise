<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { useList,useRead } from '@/core/lists'
import { current,issue } from '@/core/district'
import { stamp,money } from '@/core/format'
import { currency } from '@/core/station'
import { notify,useAction } from '@/core/notices'
import { saveSheet } from '@/core/export'
import { checks,type Fixture,type Inspection,type Restock } from '@/core/aisles'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{batch:string;fixtures:Fixture[]}>()
const emit=defineEmits<{reset:[];open:[code:string]}>()
const number=ref(props.batch)
const fixture=ref('')
const state=ref('')
const sku=ref('')
const active=shallowRef<Inspection>()
const action=ref('')
const target=ref('')
const units=ref(0)
const copies=ref(1)
const note=ref('')
const actions={label:'换签',fill:'补货',move:'移位',accept:'主管放行'}
const list=useList<Inspection>('floor/checks',current(()=>({
  batch:number.value,fixture:fixture.value,state:state.value,sku:sku.value,
})))
const {data,loading,error,refresh}=useRead<Restock>('floor/restock',current())
const {working,reason,perform}=useAction()
function edit(r:Inspection){
  active.value=r
  units.value=r.gap
  target.value=''
  note.value=''
  reason.value=''
  action.value=r.issue==='核对价签'?'label':r.issue==='错位'?'move':r.gap?'fill':'accept'
}
function complete(){
  perform(async()=>{
    const ref=await issue<Inspection>('floor/checks/'+active.value!.id+'/resolve',{
      action:action.value,target:target.value,copies:copies.value,units:units.value,note:note.value,
    })
    notify('巡架已签回',ref.response||ref.id)
    active.value=undefined
    list.refresh()
    refresh()
  },true)
}
function exportList(){
  const d=data.value!
  saveSheet('补面交接单-'+d.warehouse,['货号','商品','规格','需求','可供','整件','散件','缺口','交付点'],
    d.items.map(r=>[r.sku,r.name,r.pack,r.units,r.delivery,r.cases,r.pieces,r.short,
      r.destinations.map(a=>a.fixture+' × '+a.units+' ('+a.check+')').join('、')]))
}
</script>

<template>
  <div class="surface">
    <header class="desk-title"><h2>全店补面交接 · {{data?.warehouse}}</h2>
      <div class="actions"><button class="btn" @click="refresh">重算</button>
        <button class="btn-primary" @click="exportList" :disabled="!data?.items.length">导出补面单</button>
      </div>
    </header>
    <AsyncState :loading :error :empty="!data?.items.length" label="现场暂无待补商品" inline @retry="refresh">
      <template v-if="data">
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>商品</th><th>货架与需求</th><th class="num">可供</th><th class="num">本次交接</th>
              <th class="num">整件</th><th class="num">散件</th><th class="num">缺口</th></tr></thead>
            <tbody><tr v-for="r in data.items" :key="r.sku">
              <td>{{r.name}}<p class="subtle">{{r.sku}} · {{r.pack}} {{r.unit}}/件</p></td>
              <td><p v-for="d in r.destinations" :key="d.check">{{d.fixture}} × {{d.units}} {{r.unit}}</p></td>
              <td class="num">{{r.available}}</td><td class="num">{{r.delivery}}</td><td class="num">{{r.cases}}</td>
              <td class="num">{{r.pieces}}</td><td class="num">{{r.short}}</td>
            </tr></tbody>
          </table>
        </div>
        <p class="pad subtle">建议送货顺序　{{data.route.path.join(' → ')}}　共 {{data.route.steps}} 步</p>
      </template>
    </AsyncState>
  </div>
  <div class="surface">
    <div class="tools">
      <input v-model.trim.lazy="number" placeholder="巡架批次" aria-label="巡架批次">
      <button v-if="number" class="btn-link" @click="number='';emit('reset')">全部批次</button>
      <input v-model.trim.lazy="sku" placeholder="货号" aria-label="货号" size="11">
      <select v-model="fixture" aria-label="巡架货位"><option value="">全部货位</option>
        <option v-for="r in fixtures" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}</option>
      </select>
      <select v-model="state" aria-label="办理情况"><option value="">全部情况</option>
        <option v-for="([text],k) in checks" :key="k" :value="k">{{text}}</option>
      </select>
      <button class="btn" @click="list.refresh">查询</button>
    </div>
    <RecordSet :source="list" label="暂无巡架记录" hint="在卖场图上选择货架，打开陈列清单即可点数。">
      <template #default="{items}">
        <table class="grid-table">
          <thead><tr><th>批次</th><th>位置</th><th>商品</th><th class="num">实数 / 应有</th><th class="num">签价</th>
            <th>巡架结果</th><th>处理</th><th>签回</th></tr></thead>
          <tbody><tr v-for="r in items" :key="r.id">
            <td>{{r.batch}}<p class="subtle">{{stamp(r.recorded)}} · {{r.clerk}}</p></td>
            <td><button class="btn-link" @click="emit('open',r.fixture)">{{r.fixture}}</button></td>
            <td>{{r.name}}<p class="subtle">{{r.sku}}</p></td>
            <td class="num">{{r.units}} / {{r.expected}} {{r.unit}}</td><td class="num">{{money(r.tag,currency)}}</td>
            <td>{{r.issue||'相符'}}<p class="subtle" v-if="r.gap">缺 {{r.gap}} {{r.unit}}</p></td>
            <td><StateTag :value="r.state" :terms="checks"/></td>
            <td><button v-if="r.state==='open'" class="btn btn-small" @click="edit(r)">办理</button>
              <span v-else>{{r.response}}</span></td>
          </tr></tbody>
        </table>
      </template>
    </RecordSet>
  </div>
  <Modal v-if="active" :title="active.name+' · '+active.fixture" :subtitle="active.id+' · '+active.issue"
    submit="确认签回" :pending="working" :error="reason" @submit="complete" @close="active=undefined">
    <div class="stack">
      <label class="field"><span>处理结果</span><select v-model="action">
        <option v-for="(name,k) in actions" :key="k" :value="k">{{name}}</option>
      </select></label>
      <label class="field" v-if="action==='fill'"><span>补货数量</span><input type="number" required v-model="units"></label>
      <label class="field" v-if="action==='label'"><span>换签份数</span><input type="number" min="1" required v-model="copies"></label>
      <label class="field" v-if="action==='move'"><span>移至</span><select v-model="target" required>
        <option v-for="r in fixtures" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}</option>
      </select></label>
      <label class="field"><span>签回说明</span><textarea v-model.trim="note" rows="3"/></label>
    </div>
  </Modal>
</template>
