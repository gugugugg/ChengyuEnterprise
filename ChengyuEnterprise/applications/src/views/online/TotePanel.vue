<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Printer } from 'lucide-vue-next'
import { doc,get,post } from '@/core/rpc'
import { type ToteDetail,toteStates,waveAction,warehouseSite } from '@/core/waves'
import { sections } from '@/core/commerce'
import { useAction,notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { printSheets } from '@/core/paper'
import { qty,numeric } from '@/core/format'
import Ask from '@/shared/Ask.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{id:string;store:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const path=doc('picking/totes',props.id)
const {data:r,loading,error,refresh}=useRead<ToteDetail>(path,warehouseSite(props.store))
const {perform,working,reason}=useAction()
const action=ref('')
const assignment=ref('')
const measured=ref<number|string>('')
const seal=ref('')
const note=ref('')
const tolerance=ref(30)
const variance=computed(()=>r.value&&measured.value!==''?Number(measured.value)-r.value.expected:0)
watch(r,data=>{
  if (data) {
    measured.value=data.weight??data.expected
    seal.value=data.scan_code||''
  }
})
async function operate(why:string) {
  r.value=await post<ToteDetail>(path+'/'+action.value,{...waveAction(props.store),reason:why,line:assignment.value})
  emit('changed')
}
function transfer() {
  perform(async()=>{
    const result=await post<ToteDetail>(path+'/seal',{
      ...waveAction(props.store),weight:Number(measured.value),seal:seal.value,note:note.value,tolerance:tolerance.value,
    })
    notify('周转箱已封签',result.scan_code||result.id)
    emit('changed')
    emit('close')
  },true)
}
function paper() {
  perform(async()=>{
    const result=await get<{text:string}>(path+'/label',warehouseSite(props.store))
    printSheets({title:'周转箱标识',compact:true,receipt:result.text})
  })
}
</script>

<template>
  <Modal title="周转箱" size="lg" :subtitle="id" :submit="r?.state==='open'?'确认封签':undefined" :pending="working"
    :disabled="!r?.contents.length" :error="reason" @submit="transfer" @close="$emit('close')">
    <template #extra>
      <button class="btn-icon" title="打印箱签" type="button" @click="paper"><Printer :size="17"/></button>
    </template>
    <AsyncState :loading :error @retry="refresh">
      <div class="stack" v-if="r">
        <div class="row-between wrap">
          <strong>{{ r.label }} · {{ sections[r.storage] }}</strong>
          <span>{{ r.order_id }}</span><StateTag :value="r.state" :terms="toteStates"/>
        </div>
        <dl class="detail-grid three">
          <div><dt>净重（克）</dt><dd>{{ numeric(r.net_grams) }}</dd></div>
          <div><dt>皮重（克）</dt><dd>{{ numeric(r.tare) }}</dd></div>
          <div><dt>应有毛重（克）</dt><dd>{{ numeric(r.expected) }}</dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr>
              <th>商品</th><th>货位 / 批次</th><th class="num">数量</th><th class="num">净重（克）</th>
              <th v-if="r.state==='open'">操作</th>
            </tr></thead>
            <tbody><tr v-for="c in r.contents" :key="c.assignment">
              <td>{{ c.name }}<span class="aux mono">{{ c.sku }}</span></td>
              <td>{{ c.bin }}<span class="aux">{{ c.batch }}</span></td>
              <td class="num">{{ qty(c.quantity) }} {{ c.unit }}</td><td class="num">{{ numeric(c.mass) }}</td>
              <td v-if="r.state==='open'">
                <button class="btn-link" type="button" @click="assignment=c.assignment;action='take'">移出</button>
              </td>
            </tr></tbody>
          </table>
        </div>
        <template v-if="r.state==='open'">
          <div class="form-grid three">
            <label class="field">实称毛重（克）<input type="number" min="0" v-model="measured" required></label>
            <label class="field">允许误差（克）<input type="number" min="0" v-model="tolerance" required></label>
            <label class="field">封签号<input v-model.trim="seal" placeholder="留空自动生成"></label>
          </div>
          <p v-if="variance" :class="Math.abs(variance)>tolerance?'warning':'gloss'">重量差异 {{ variance }} 克</p>
          <label class="field">复核说明<textarea rows="2" v-model.trim="note" :required="Math.abs(variance)>tolerance"/></label>
        </template>
        <div v-else class="row-between wrap">
          <span>{{ r.scan_code }}　{{ r.checker }}</span><strong>实称 {{ numeric(r.weight) }} 克</strong>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="r?.state==='sealed'" class="btn-link" @click="action='reopen'">拆封重装</button>
      <span class="grow"/>
      <button class="btn-primary" @click="$emit('close')">关闭</button>
    </template>
  </Modal>
  <Ask v-if="action==='reopen'" title="拆封重装" submit="拆封" memo="原因" :operation="operate" @close="action=''"/>
  <Ask v-if="action==='take'" title="移出整行" submit="移出" :operation="operate" @close="action=''">
    <p>商品将退回分货台，可重新按温区分货。</p>
  </Ask>
</template>
