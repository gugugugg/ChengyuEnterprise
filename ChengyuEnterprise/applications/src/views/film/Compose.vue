<script setup lang="ts">
import { computed, ref } from 'vue'
import { ChevronDown, ChevronUp, Files } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { shop, currency, storeShort, today } from '@/core/station'
import { money, numeric } from '@/core/format'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import type { MachineList, Selection, Roll } from '@/core/film'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const emit=defineEmits<{done:[roll:Roll];close:[]}>()
const title=ref(storeShort(shop.value)+' · '+today.value+' 营业留存')
const model=ref('workroom')
const purpose=ref('original')
const order=ref('time')
const start=ref(today.value)
const end=ref(today.value)
const kinds=ref<string[]>(['sale','refund'])
const section=ref('营业处')
const author=ref('')
const reference=ref('')
const shift=ref('')
const after=ref('')
const through=ref('')
const expiry=ref('')
const notes=ref('')
const optional=ref(false)
const {working,reason,perform}=useAction()
const machines=useRead<MachineList>('films/models',current())
const config=computed(()=>machines.data.value?.items.find(r=>r.code===model.value))
const references=computed(()=>reference.value.split(/[,，\s]+/).filter(Boolean))
const criteria=computed(()=>({
  from:start.value,to:end.value,kinds:kinds.value.join(','),order_by:order.value,
  references:references.value.join(','),author:author.value,shift:shift.value,after:after.value,through:through.value,
}))
const {data:proof,loading,error,refresh}=useRead<Selection>('films/preview',current(()=>({...criteria.value,limit:6})),
  ()=>!!start.value&&!!end.value&&kinds.value.length>0)
const net=computed(()=>proof.value?.categories.filter(c=>['sale','refund'].includes(c.kind)).reduce((value,c)=>value+c.amount,0))
function store() {
  perform(async()=>{
    const record=await issue<Roll>('films',{
      ...criteria.value,label:title.value,purpose:purpose.value,template:model.value,kinds:kinds.value,
      references:references.value,section:section.value,notes:notes.value,hold_until:expiry.value||undefined,
    })
    notify('已选定 '+numeric(record.originals)+' 份原件',record.label)
    emit('done',record)
  },true)
}
</script>

<template>
  <Modal title="编一卷" :subtitle="shop.name" size="xl" submit="登记并选件"
    :pending="working" :error="reason" :disabled="!proof?.total||loading" @close="emit('close')" @submit="store">
    <AsyncState :loading="machines.loading.value" :error="machines.error.value" @retry="machines.refresh">
      <div class="split-fields" v-if="machines.data.value">
        <div class="stack">
          <label class="field"><span>卷名</span><input v-model.trim="title" required></label>
          <div class="form-grid">
            <label class="field"><span>营业起日</span><input type="date" v-model="start" required></label>
            <label class="field"><span>营业讫日</span><input type="date" v-model="end" :min="start" required></label>
          </div>
          <div class="field">
            <span>原件范围</span>
            <div class="types">
              <label v-for="(name,key) in machines.data.value.kinds" :key="key" class="row-tight">
                <input type="checkbox" v-model="kinds" :value="key">{{name}}
              </label>
            </div>
          </div>
          <div class="form-grid">
            <label class="field"><span>联次</span><select v-model="purpose">
              <option v-for="(name,code) in machines.data.value.purposes" :key="code" :value="code">{{name}}</option>
            </select></label>
            <label class="field"><span>编排</span><select v-model="order">
              <option v-for="(name,code) in machines.data.value.orders" :key="code" :value="code">{{name}}</option>
            </select></label>
            <label class="field"><span>式样</span><select v-model="model">
              <option v-for="r in machines.data.value.items" :key="r.code" :value="r.code">{{r.name}}</option>
            </select></label>
            <label class="field"><span>归档部门</span><input v-model.trim="section"></label>
          </div>
          <p class="gloss" v-if="config">
            JB {{config.edition}}　·　{{config.encoding}}　·　{{config.layout.columns}} 栏
            × {{config.layout.height}} 行　·　每栏 {{config.line_width}} 字位
          </p>
          <button type="button" class="btn-link" :aria-expanded="optional" @click="optional=!optional">
            单号、班次与保管期限
            <ChevronUp v-if="optional" :size="16"/><ChevronDown v-else :size="16"/>
          </button>
          <template v-if="optional">
            <label class="field"><span>业务号</span><input v-model.trim="reference" placeholder="多个单号以逗号分隔"></label>
            <div class="form-grid">
              <label class="field"><span>经办人</span><input v-model.trim="author"></label>
              <label class="field"><span>收银班次</span><input v-model.trim="shift"></label>
              <label class="field"><span>起始时刻</span><input type="time" v-model="after"></label>
              <label class="field"><span>截止时刻</span><input type="time" v-model="through"></label>
              <label class="field"><span>保管至</span><input type="date" v-model="expiry"></label>
              <label class="field"><span>备注</span><input v-model.trim="notes"></label>
            </div>
          </template>
        </div>
        <div class="collection stack">
          <div class="row-between">
            <h3 class="row-tight"><Files :size="18"/>选件清单</h3>
            <span class="gloss">{{currency}}</span>
          </div>
          <AsyncState :error="error" :loading="loading" :empty="!proof?.total" @retry="refresh"
            label="还没有选中的原件" hint="请核对营业期间、单据类别和选取条件。">
            <template v-if="proof">
              <div class="row-between wrap">
                <span class="tally">{{numeric(proof.total)}} <small>份</small></span>
                <span>营业额　<strong>{{money(net,currency,true)}}</strong></span>
              </div>
              <div class="surface grid-wrap">
                <table class="grid-table">
                  <thead><tr><th>单据</th><th class="num">件数</th><th class="num">金额</th><th class="num">税额</th></tr></thead>
                  <tbody>
                    <tr v-for="g in proof.categories" :key="g.kind">
                      <td>{{g.title}}</td><td class="num">{{numeric(g.count)}}</td>
                      <td class="num">{{money(g.amount,currency)}}</td><td class="num">{{money(g.tax,currency)}}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <h3>卷首抽样</h3>
              <div>
                <div class="row-between proof" v-for="r of proof.items" :key="r.kind+r.reference">
                  <div><strong class="mono">{{r.reference}}</strong><span class="aux">{{r.day}} · {{r.title}}</span></div>
                  <span class="num">{{money(r.amount,r.currency)}}</span>
                </div>
              </div>
            </template>
          </AsyncState>
        </div>
      </div>
    </AsyncState>
  </Modal>
</template>

<style scoped>
.types { display:grid; grid-template-columns:repeat(auto-fit,minmax(102px,1fr)); gap:9px }
.collection { background:var(--light); border-radius:8px; padding:20px; align-self:start; min-width:0 }
.tally { font:600 28px var(--font-number); color:var(--port) }
.tally small { font:14px var(--font-ui) }
.proof { padding-block:8px; border-top:1px solid var(--line) }
</style>
