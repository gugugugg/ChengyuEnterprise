<script setup lang="ts">
import { computed, ref } from 'vue'
import { FileInput, ScanSearch } from 'lucide-vue-next'
import { current, shortName } from '@/core/district'
import { categories, leaves, type CentralSlip, type Loan, type RequestInfo } from '@/core/film'
import { useList, useRead } from '@/core/lists'
import { money } from '@/core/format'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import ShopSelect from '@/shared/ShopSelect.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import Apply from './Apply.vue'

const props=withDefaults(defineProps<{folder?:string;initial?:string;eligible?:boolean}>(),{eligible:true})
const emit=defineEmits<{created:[receipt:Loan];folder:[code:string]}>()
const home=ref('')
const kind=ref('')
const q=ref(props.initial||'')
const from=ref('')
const to=ref('')
const part=ref<number>()
const relation=ref('')
const selected=ref<CentralSlip[]>([])
const form=ref<RequestInfo>()
const terms=current(()=>({
  number:q.value,home:home.value,kind:kind.value,folder:props.folder,
  from:from.value,to:to.value,leaf:part.value,
}))
const list=useList<CentralSlip>('film-index/search',terms)
const {data,loading,error,refresh}=useRead<{matches:CentralSlip[];parents:CentralSlip[];attached:CentralSlip[]}>(
  'film-index/links',current(()=>({key:relation.value})),()=>!!relation.value)
const books=computed(()=>data.value?[
  {name:'原业务',rows:data.value.parents},{name:'本号原件',rows:data.value.matches},{name:'跟单',rows:data.value.attached},
].filter(g=>g.rows.length):[])
const folder=computed(()=>selected.value[0]?.folder)
function active(item:CentralSlip) {
  return folder.value===item.folder&&selected.value.some(r=>r.serial_no===item.serial_no)
}
function toggle(item:CentralSlip) {
  if(active(item))selected.value=selected.value.filter(r=>r.serial_no!==item.serial_no)
  else selected.value.push(item)
}
function compose(choices:CentralSlip[]) {
  const item=choices[0]
  form.value={
    source:'directory',folder:item.folder,label:item.label,volume:item.volume,
    serials:choices.map(r=>r.serial_no),references:choices.map(r=>r.reference),
  }
}
function reset() {
  q.value=from.value=to.value=home.value=kind.value=list.search.value=''
  selected.value=[]
  part.value=undefined
}
function resume(r:Loan) {
  form.value=undefined
  relation.value=''
  selected.value=[]
  emit('created',r)
}
defineExpose({reload:list.refresh})
</script>

<template>
  <div class="surface">
    <div class="tools">
      <SearchInput v-model="list.search.value" placeholder="单号、参照号或卷名" @submit="list.find"/>
      <input v-model.trim="q" aria-label="精确业务号" placeholder="精确业务号">
      <ShopSelect v-if="!props.folder" label="保管门店" empty="全部门店" v-model="home"/>
      <input v-else type="number" min="1" v-model.number="part" aria-label="总目页码" placeholder="页码">
      <select v-model="kind" aria-label="凭单分类">
        <option value="">全部凭单</option>
        <option v-for="(title,id) in categories" :key="id" :value="id">{{title}}</option>
      </select>
      <button class="btn-link" @click="reset">重置</button>
    </div>
    <div class="paper-control">
      <div class="row-tight wrap">
        <input type="date" v-model="from" aria-label="营业首日"><span>至</span><input type="date" v-model="to" aria-label="营业末日">
      </div>
      <div class="actions" v-if="eligible!==false">
        <span v-if="selected.length" class="gloss">{{selected[0].label}} · {{selected.length}} 件</span>
        <button v-if="selected.length" class="btn-link" @click="selected=[]">清空</button>
        <button class="btn-primary btn-small" :disabled="!selected.length" @click="compose(selected)"><FileInput :size="15"/>申请调阅</button>
      </div>
    </div>
    <RecordSet :source="list" label="未找到列册凭单" hint="按原单所属门店或业务号查询，确认该卷已列册。" scroll>
      <template #default="{items}">
        <table class="grid-table">
          <thead>
            <tr>
              <th v-if="eligible!==false">选件</th><th>原单</th><th>营业日</th>
              <th v-if="!props.folder">保管店 / 营业卷</th><th>参照号</th>
              <th class="num">金额</th><th>底片页</th><th class="stick">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.folder+'-'+r.serial_no">
              <td v-if="eligible!==false">
                <input type="checkbox" :aria-label="'选取 '+r.reference" :checked="active(r)" :disabled="!!folder&&folder!==r.folder" @change="toggle(r)">
              </td>
              <td>
                <button class="stub-number" @click="relation=r.reference">{{r.reference}}</button>
                <span class="aux">{{categories[r.kind]}} · 第 {{r.serial_no}} 张</span>
              </td>
              <td class="nowrap">{{r.trading_day}}<span class="aux">{{r.clock_time}}</span></td>
              <td v-if="!props.folder">
                <button class="btn-link" @click="emit('folder',r.folder)">{{r.label}}</button>
                <span class="aux">{{shortName(r.home)}} · {{r.volume}}</span>
              </td>
              <td><button class="stub-number" v-if="r.parent" @click="relation=r.parent">{{r.parent}}</button><template v-else>—</template></td>
              <td class="num">{{money(r.amount,r.currency,true)}}</td>
              <td>{{leaves(r.first_page,r.pages)}}</td>
              <td class="stick">
                <div class="row-tight">
                  <button class="btn-link" v-if="eligible!==false" @click="compose([r])">请阅</button>
                  <button class="btn-icon" aria-label="原件关系" @click="relation=r.reference"><ScanSearch :size="16"/></button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </template>
    </RecordSet>
    <Modal size="lg" title="参照与跟单" :subtitle="relation" v-if="relation" @close="relation=''">
      <AsyncState :loading="loading" :error="error" :empty="!books.length" label="没有已列册的关联业务" @retry="refresh">
        <div class="stack">
          <div v-for="g of books" :key="g.name" class="surface">
            <h3 class="section-heading">{{g.name}}</h3>
            <div v-for="item of g.rows" :key="item.folder+item.serial_no" class="body-line">
              <div>
                <strong class="mono">{{item.reference}}</strong>
                <span class="aux">{{shortName(item.home)}} · {{item.label}} / {{item.first_page}} 页</span>
              </div>
              <span>{{categories[item.kind]}}　{{money(item.amount,item.currency,true)}}</span>
              <button class="btn-link" @click="compose([item])">申请调阅</button>
            </div>
          </div>
        </div>
      </AsyncState>
    </Modal>
    <Apply v-if="form" :request="form" @created="resume" @close="form=undefined"/>
  </div>
</template>

<style scoped>
input[type=number] { width:100px }
</style>
